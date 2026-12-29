"""Bilgi doğrulama. Özetler OpenAlex'ten gelir; yapay zekâya yalnızca onaylanan metin gider."""

from dataclasses import dataclass
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ai import AiUnavailable
from ..ai.claims import (
    COMPARE_SYSTEM,
    UNCITED_SYSTEM,
    VERSION,
    CompareAnswer,
    UncitedAnswer,
)
from ..ai.rule_check import fingerprint
from ..ai.tasks import task_message
from ..analyzers.claims import (
    PAIRS_PER_REQUEST,
    Chunk,
    Pair,
    check_pair,
    compare_text,
    fetch_abstracts,
    find_chunks,
    find_pairs,
    needs_abstract,
    uncited_claims,
)
from ..analyzers.references import short_label
from ..analyzers.rules import RuleContext
from ..analyzers.service import rule_context
from ..documents.structure import word_count
from ..models import AiAnswer, Document, Reference
from .ai import AiApproval, check_approval
from .documents import DbSession, TextRange, get_document

router = APIRouter(prefix="/documents/{document_id}/claims", tags=["bilgi doğrulama"])

# Beş özetin karşılaştırılması tek soruluk isteklerden uzun sürer.
_SECONDS = 120

PairStatus = Literal[
    "supported",
    "partial",
    "contradicts",
    "not_assessable",
    # Kaynağa ulaşılamadı
    "unchecked",
    # Henüz denetlenmedi
    "waiting",
]


class PairView(TextRange):
    reference_id: int
    label: str
    status: PairStatus
    reason: str
    # Özetten, sonucun dayandığı yer
    quote: str
    url: str | None


class UncitedView(TextRange):
    reason: str


class ClaimsView(BaseModel):
    cited_sentences: int
    pairs: list[PairView]
    uncited: list[UncitedView]
    # Kaynakçada karşılığı bulunamayan atıflar
    unmatched: int
    # Atıfsız iddia için incelenecek ve incelenmiş metin parçası
    chunks: int
    searched: int


class ClaimRequest(BaseModel):
    kind: Literal["compare", "uncited"]
    marks: list[str]
    label: str
    pairs: int
    text: str
    word_count: int
    fingerprint: str


class ClaimRequests(BaseModel):
    configured: bool
    items: list[ClaimRequest]
    without_abstract: int
    unchecked: int


class ClaimApproval(AiApproval):
    kind: Literal["compare", "uncited"]
    marks: list[str] = Field(min_length=1, max_length=PAIRS_PER_REQUEST)


@dataclass
class _Claims:
    document: Document
    context: RuleContext
    pairs: list[Pair]
    chunks: list[Chunk]


@router.get("")
def read_claims(document_id: int, session: DbSession) -> ClaimsView:
    """Alınmış sonuçlar. Hiçbir şey göndermez."""
    return claims_view(_load(session, document_id))


@router.post("/abstracts")
def read_abstracts(document_id: int, request: Request, session: DbSession) -> ClaimsView:
    """Atıf yapılan kaynakların özetlerini alır. OpenAlex'e yalnızca DOI veya başlık gider."""
    references = {p.reference.id: p.reference for p in _load(session, document_id).pairs}
    wanted = [(key, dict(r.fields)) for key, r in references.items() if needs_abstract(r)]
    # Yanıt beklenirken veritabanı kilitli kalmasın.
    session.commit()
    found = fetch_abstracts(wanted, request.app.state.make_source_client)
    session.expire_all()
    for key, abstract in found.items():
        # Belge bu sırada silinmiş veya kaynakça değişmiş olabilir.
        if reference := session.get(Reference, key):
            reference.source_abstract = abstract
    session.commit()
    return claims_view(_load(session, document_id))


@router.get("/requests")
def preview_claims(document_id: int, request: Request, session: DbSession) -> ClaimRequests:
    """Henüz yanıtı olmayan istekler. Hiçbir şey göndermez."""
    claims = _load(session, document_id)
    answers = claims.context.ai_answers
    # Aynı cümle ve özet iki kez geçiyorsa bir kez sorulur.
    ready = list({p.mark: p for p in claims.pairs if p.abstract and p.mark not in answers}.values())
    items = []
    for start in range(0, len(ready), PAIRS_PER_REQUEST):
        batch = ready[start : start + PAIRS_PER_REQUEST]
        items.append(
            _request("compare", [p.mark for p in batch], "Cümle ve özet", compare_text(batch))
        )
    for chunk in claims.chunks:
        if chunk.mark not in answers:
            label = ", ".join(dict.fromkeys(chunk.labels))
            items.append(_request("uncited", [chunk.mark], label, chunk.text))
    statuses = [p.reference.source_abstract.get("status") for p in claims.pairs]
    return ClaimRequests(
        configured=request.app.state.make_ai_client().configured,
        items=items,
        without_abstract=statuses.count("missing"),
        unchecked=statuses.count("unreachable") + statuses.count(None),
    )


@router.post("/requests")
def send_claims(
    document_id: int, approval: ClaimApproval, request: Request, session: DbSession
) -> ClaimsView:
    """Pencerede onaylanan tek isteği gönderir ve yanıtını saklar."""
    claims = _load(session, document_id)
    if approval.kind == "compare":
        by_mark = {p.mark: p for p in claims.pairs if p.abstract}
        batch = [by_mark[mark] for mark in approval.marks if mark in by_mark]
        message, system, answer_type = compare_text(batch), COMPARE_SYSTEM, CompareAnswer
        check_approval(approval, _mark("compare", message))
    else:
        text = next((c.text for c in claims.chunks if c.mark == approval.marks[0]), "")
        message, system, answer_type = task_message(text), UNCITED_SYSTEM, UncitedAnswer
        check_approval(approval, _mark("uncited", text))
    if all(mark in claims.context.ai_answers for mark in approval.marks):
        return claims_view(claims)

    client = request.app.state.make_ai_client()
    # Yanıt beklenirken veritabanı kilitli kalmasın.
    session.commit()
    try:
        answer = client.ask(system, message, answer_type, _SECONDS)
    except AiUnavailable as error:
        raise HTTPException(502, str(error)) from error
    if isinstance(answer, CompareAnswer):
        rows = {item.number: item.model_dump() for item in answer.items}
        found = {mark: rows[n] for n, mark in enumerate(approval.marks, 1) if n in rows}
        if not found:
            raise HTTPException(502, "Gemini'nin yanıtı okunamadı. Yeniden deneyin.")
    else:
        found = {approval.marks[0]: answer.model_dump()}
    session.expire_all()
    # Belge bu sırada silinmiş olabilir.
    get_document(session, document_id)
    _store(session, document_id, client.model, found)
    session.commit()
    return claims_view(_load(session, document_id))


def _load(session: Session, document_id: int) -> _Claims:
    document = get_document(session, document_id)
    return load_claims(document, rule_context(session, document))


def load_claims(document: Document, context: RuleContext) -> _Claims:
    return _Claims(document, context, find_pairs(context, document.citations), find_chunks(context))


def _mark(kind: str, text: str) -> str:
    return fingerprint(kind, text, VERSION)


def _request(kind: str, marks: list[str], label: str, text: str) -> ClaimRequest:
    return ClaimRequest(
        kind=kind,
        marks=marks,
        label=label,
        pairs=len(marks) if kind == "compare" else 0,
        text=text,
        word_count=word_count(text),
        fingerprint=_mark(kind, text),
    )


def _store(session: Session, document_id: int, model: str, answers: dict[str, dict]) -> None:
    """Aynı istek bu sırada ikinci kez gönderildiyse ilk yanıt korunur."""
    query = select(AiAnswer.fingerprint).where(
        AiAnswer.document_id == document_id, AiAnswer.fingerprint.in_(answers)
    )
    known = set(session.scalars(query))
    session.add_all(
        AiAnswer(document_id=document_id, fingerprint=mark, model=model, answer=answer)
        for mark, answer in answers.items()
        if mark not in known
    )


def claims_view(claims: _Claims) -> ClaimsView:
    context = claims.context
    uncited = {}
    searched = 0
    for chunk in claims.chunks:
        if answer := context.ai_answers.get(chunk.mark):
            searched += 1
            for start, end, reason in uncited_claims(context, chunk, claims.pairs, answer):
                uncited[start] = UncitedView(start=start, end=end, reason=reason)
    return ClaimsView(
        cited_sentences=len({p.start for p in claims.pairs}),
        pairs=[_pair_view(pair, context) for pair in claims.pairs],
        uncited=list(uncited.values()),
        unmatched=sum(not c.references for c in claims.document.citations),
        chunks=len(claims.chunks),
        searched=searched,
    )


def _pair_view(pair: Pair, context: RuleContext) -> PairView:
    reference = pair.reference
    source = reference.source_abstract
    answer = context.ai_answers.get(pair.mark) if pair.abstract else None
    status, reason, quote = "waiting", "", ""
    if answer:
        status, reason, quote = check_pair(pair, answer)
    elif source.get("status") == "unreachable":
        status = "unchecked"
        reason = "OpenAlex'e ulaşılamadı. Daha sonra yeniden deneyin."
    elif source.get("status") == "missing":
        status = "not_assessable"
        reason = (
            "Kaynağın özeti OpenAlex'te yok."
            if source["title"]
            else "Kaynak OpenAlex'te bulunamadı."
        ) + " Bu, iddianın yanlış olduğunu göstermez."
    return PairView(
        start=pair.start,
        end=pair.end,
        reference_id=reference.id,
        label=short_label(reference.fields, reference.raw_text, reference.number),
        status=status,
        reason=reason,
        quote=quote,
        url=source.get("url") or None,
    )
