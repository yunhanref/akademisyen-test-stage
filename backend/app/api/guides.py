"""Yazım kılavuzundan kural taslağı çıkarma ve yetkilinin onayı."""

from typing import Any

from fastapi import APIRouter, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ai import AiUnavailable
from ..ai.rule_check import fingerprint
from ..analyzers.guide import (
    QUESTION,
    SYSTEM,
    VERSION,
    GuideAnswer,
    guide_message,
    guide_text,
    make_drafts,
    marked_text,
)
from ..analyzers.rules import RuleType, parse_rule
from ..documents.structure import word_count
from ..models import Guide, InstitutionProfile
from .ai import AiApproval, AiPreview, check_approval, make_preview
from .documents import DbSession, read_upload
from .profiles import ProfileDetail, RuleInput, get_profile, make_rule, save_rules

router = APIRouter(prefix="/profiles/{profile_id}/guide", tags=["yazım kılavuzu"])

MAX_GUIDE_CHARACTERS = 250_000
# Uzun kılavuzun yanıtı bir dakikayı aşabilir.
_SECONDS = 240


class DraftView(BaseModel):
    id: int
    rule: RuleInput
    description: str
    quote: str
    page: int | None
    # Dayanak cümle kılavuzda aynen bulundu mu?
    found: bool
    # Dayanak cümlede geçmeyen sayılar
    unsupported: list[str]
    # Kurumda aynı konuda zaten bulunan kural
    existing: str | None
    # Kurumdaki kural bununla aynı
    duplicate: bool


class GuideView(BaseModel):
    filename: str
    page_count: int | None
    word_count: int
    # Kural çıkarma henüz yapılmadıysa boştur (None).
    drafts: list[DraftView] | None
    skipped: int


class AcceptedDraft(BaseModel):
    id: int
    # Yetkilinin düzenleyip onayladığı hâli
    rule: RuleInput


class Acceptance(BaseModel):
    drafts: list[AcceptedDraft] = Field(min_length=1, max_length=200)


class AcceptanceResult(BaseModel):
    profile: ProfileDetail
    guide: GuideView


@router.get("")
def read_guide(profile_id: int, session: DbSession) -> GuideView | None:
    profile = get_profile(session, profile_id)
    guide = _find(session, profile_id)
    return guide and _view(profile, guide)


@router.post("", status_code=201)
def upload_guide(profile_id: int, file: UploadFile, session: DbSession) -> GuideView:
    """Kılavuzu bu bilgisayarda saklar; öncekinin ve bekleyen taslaklarının yerine geçer."""
    profile = get_profile(session, profile_id)
    upload = read_upload(file)
    text, pages = guide_text(upload.parsed.blocks)
    if len(text) > MAX_GUIDE_CHARACTERS:
        raise HTTPException(
            422,
            "Kılavuz tek istekte gönderilemeyecek kadar uzun. Yalnızca yazım kurallarının "
            "olduğu bölümü yükleyin.",
        )
    if old := _find(session, profile_id):
        session.delete(old)
        session.flush()
    guide = Guide(profile_id=profile_id, filename=upload.filename, text=text, pages=pages)
    session.add(guide)
    session.commit()
    return _view(profile, guide)


@router.delete("", status_code=204)
def delete_guide(profile_id: int, session: DbSession) -> None:
    """Kılavuzu ve bekleyen taslakları siler. Eklenmiş kurallar kalır."""
    session.delete(_guide(session, profile_id))
    session.commit()


@router.get("/rules")
def preview_extraction(profile_id: int, request: Request, session: DbSession) -> AiPreview:
    """Hiçbir şey göndermez."""
    text = _marked(_guide(session, profile_id))
    return make_preview(request, "Yazım kılavuzunun tamamı", QUESTION, text, _mark(text))


@router.post("/rules")
def extract_rules(
    profile_id: int, approval: AiApproval, request: Request, session: DbSession
) -> GuideView:
    """Onaylanan kılavuzu gönderir. Yanıt yalnızca taslak olur, kural eklemez."""
    guide = _guide(session, profile_id)
    text = _marked(guide)
    check_approval(approval, _mark(text))
    if guide.drafts is None:
        client = request.app.state.make_ai_client()
        # Yanıt beklenirken veritabanı kilitli kalmasın.
        session.commit()
        try:
            answer = client.ask(SYSTEM, guide_message(text), GuideAnswer, seconds=_SECONDS)
        except AiUnavailable as error:
            raise HTTPException(502, str(error)) from error
        session.expire_all()
        # Kılavuz bu sırada silinmiş veya değiştirilmiş olabilir.
        guide = _guide(session, profile_id)
        check_approval(approval, _mark(_marked(guide)))
        if guide.drafts is None:
            guide.drafts, guide.skipped = make_drafts(answer, guide.text, guide.pages)
            session.commit()
    return _view(get_profile(session, profile_id), guide)


@router.post("/accept")
def accept_drafts(profile_id: int, accepted: Acceptance, session: DbSession) -> AcceptanceResult:
    """Yetkilinin seçtiği taslakları kural yapar."""
    profile = get_profile(session, profile_id)
    guide = _guide(session, profile_id)
    waiting = {draft["id"] for draft in guide.drafts or []}
    chosen = {item.id for item in accepted.drafts}
    if not chosen <= waiting or len(chosen) != len(accepted.drafts):
        raise HTTPException(409, "Taslaklar bu sırada değişti. Sayfayı yenileyin.")
    profile.rules.extend(make_rule(item.rule) for item in accepted.drafts)
    guide.drafts = [draft for draft in guide.drafts if draft["id"] not in chosen]
    detail = save_rules(session, profile)
    return AcceptanceResult(profile=detail, guide=_view(profile, guide))


@router.delete("/drafts/{draft_id}")
def reject_draft(profile_id: int, draft_id: int, session: DbSession) -> GuideView:
    guide = _guide(session, profile_id)
    left = [draft for draft in guide.drafts or [] if draft["id"] != draft_id]
    if len(left) == len(guide.drafts or []):
        raise HTTPException(404, "Taslak bulunamadı.")
    guide.drafts = left
    session.commit()
    return _view(get_profile(session, profile_id), guide)


def _find(session: Session, profile_id: int) -> Guide | None:
    return session.scalar(select(Guide).where(Guide.profile_id == profile_id))


def _guide(session: Session, profile_id: int) -> Guide:
    guide = _find(session, profile_id)
    if guide is None:
        raise HTTPException(404, "Önce yazım kılavuzunu yükleyin.")
    return guide


def _marked(guide: Guide) -> str:
    return marked_text(guide.text, guide.pages)


def _mark(text: str) -> str:
    return fingerprint(QUESTION, text, VERSION)


def _view(profile: InstitutionProfile, guide: Guide) -> GuideView:
    topics: dict[str, str] = {}
    for rule in profile.rules:
        parsed = parse_rule(RuleType(rule.rule_type), rule.params, rule.scope)
        topics[parsed.topic(rule.scope)] = parsed.describe(rule.scope)
    return GuideView(
        filename=guide.filename,
        page_count=guide.pages[-1][1] if guide.pages else None,
        word_count=word_count(guide.text),
        drafts=None if guide.drafts is None else [_draft(d, topics) for d in guide.drafts],
        skipped=guide.skipped,
    )


def _draft(draft: dict[str, Any], topics: dict[str, str]) -> DraftView:
    parsed = parse_rule(RuleType(draft["rule_type"]), draft["params"], draft["scope"])
    description = parsed.describe(draft["scope"])
    existing = topics.get(parsed.topic(draft["scope"]))
    place = f"PDF s. {draft['page']}" if draft["page"] else "Kılavuz"
    return DraftView(
        id=draft["id"],
        rule=RuleInput(
            rule_type=draft["rule_type"],
            params=draft["params"],
            scope=draft["scope"],
            severity=draft["severity"],
            # Kılavuzda bulunamayan söz dayanak diye yazılmaz.
            source_clause=f"{place}: “{draft['quote']}”"[:2000] if draft["found"] else None,
        ),
        description=description,
        quote=draft["quote"],
        page=draft["page"],
        found=draft["found"],
        unsupported=draft["unsupported"],
        existing=existing,
        duplicate=existing == description,
    )
