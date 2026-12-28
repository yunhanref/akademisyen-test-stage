"""Kurum profilleri, kuralları ve belgenin kurallara göre denetim raporu."""

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from ..analyzers.presets import PRESETS
from ..analyzers.rules import Outcome, RuleStatus, RuleType, parse_rule
from ..analyzers.service import (
    check_rules,
    forget_rule_results,
    refresh_rules,
    rule_context,
    rule_method,
)
from ..documents.headings import SectionRole
from ..models import Document, FindingMethod, InstitutionProfile, Rule, Severity
from .documents import DbSession, DocumentDetail, document_detail, get_document

router = APIRouter(tags=["kurum kuralları"])


class RuleInput(BaseModel):
    # Boşsa kuralın açıklaması ad olur.
    name: str = Field(default="", max_length=200)
    rule_type: RuleType
    params: dict[str, Any]
    scope: SectionRole | None = None
    severity: Severity = Severity.MEDIUM
    source_clause: str | None = Field(default=None, max_length=2000)
    is_active: bool = True


class RuleView(RuleInput):
    model_config = ConfigDict(from_attributes=True)

    id: int
    # "Özet: en fazla 400 kelime" gibi, kuralın okunur hâli
    description: str


class ProfileSummary(BaseModel):
    id: int
    name: str
    description: str
    rule_count: int
    active_count: int


class ProfileDetail(ProfileSummary):
    rules: list[RuleView]


class ProfileInput(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)


class NewProfile(BaseModel):
    # Hazır profilden veya kopyadan ad verilmezse kendiliğinden konur.
    name: str = Field(default="", max_length=200)
    description: str = Field(default="", max_length=2000)
    copy_of: int | None = None
    preset: str | None = None


class PresetView(BaseModel):
    key: str
    name: str
    description: str
    rule_count: int


class ProfileChoice(BaseModel):
    profile_id: int | None


class TextPlace(BaseModel):
    start: int
    end: int


class RuleResult(BaseModel):
    # Henüz kaydedilmemiş kural denenirken boştur.
    rule_id: int | None
    name: str
    rule_type: RuleType
    severity: Severity
    source_clause: str | None
    description: str
    # Karşılaştırmada aynı konudaki kurallar yan yana gelir.
    topic: str
    status: RuleStatus
    method: FindingMethod
    # Doğruysa sonuç için kullanıcının yapay zekâya sorması gerekir.
    needs_ai: bool
    message: str
    details: list[str]
    places: list[TextPlace]


class RuleReport(BaseModel):
    profile_id: int
    profile_name: str
    passed: int
    failed: int
    not_checked: int
    results: list[RuleResult]


# --- Profiller ------------------------------------------------------------------------------


@router.get("/profiles")
def list_profiles(session: DbSession) -> list[ProfileSummary]:
    profiles = session.scalars(
        select(InstitutionProfile)
        .options(selectinload(InstitutionProfile.rules))
        .order_by(InstitutionProfile.id)
    )
    return [ProfileSummary(**_summary(profile)) for profile in profiles]


@router.get("/profile-presets")
def list_presets() -> list[PresetView]:
    return [
        PresetView(
            key=key,
            name=preset["name"],
            description=preset["description"],
            rule_count=len(preset["rules"]),
        )
        for key, preset in PRESETS.items()
    ]


@router.post("/profiles", status_code=201)
def create_profile(new: NewProfile, session: DbSession) -> ProfileDetail:
    name, description = new.name.strip(), new.description
    rules: list[Rule] = []
    if new.copy_of is not None:
        source = get_profile(session, new.copy_of)
        name = name or _free_name(session, f"{source.name[:180]} (kopya)")
        description = description or source.description
        rules = [
            Rule(**{c: getattr(rule, c) for c in _RULE_COLUMNS})
            for rule in sorted(source.rules, key=lambda rule: rule.id)
        ]
    elif new.preset is not None:
        preset = PRESETS.get(new.preset)
        if preset is None:
            raise HTTPException(404, "Hazır profil bulunamadı.")
        name = name or _free_name(session, preset["name"])
        description = description or preset["description"]
        rules = [Rule(**rule) for rule in preset["rules"]]
    _check_name(session, name)
    profile = InstitutionProfile(name=name, description=description, rules=rules)
    session.add(profile)
    session.commit()
    return _detail(profile)


@router.get("/profiles/{profile_id}")
def read_profile(profile_id: int, session: DbSession) -> ProfileDetail:
    return _detail(get_profile(session, profile_id))


@router.put("/profiles/{profile_id}")
def rename_profile(profile_id: int, new: ProfileInput, session: DbSession) -> ProfileDetail:
    profile = get_profile(session, profile_id)
    name = new.name.strip()
    _check_name(session, name, except_id=profile_id)
    profile.name, profile.description = name, new.description
    session.commit()
    return _detail(profile)


@router.delete("/profiles/{profile_id}", status_code=204)
def delete_profile(profile_id: int, session: DbSession) -> None:
    profile = get_profile(session, profile_id)
    forget_rule_results(session, profile_id)
    session.execute(
        update(Document).where(Document.profile_id == profile_id).values(profile_id=None)
    )
    session.delete(profile)
    session.commit()


# --- Kurallar -------------------------------------------------------------------------------


@router.post("/profiles/{profile_id}/rules", status_code=201)
def add_rule(profile_id: int, new: RuleInput, session: DbSession) -> ProfileDetail:
    profile = get_profile(session, profile_id)
    profile.rules.append(make_rule(new))
    return save_rules(session, profile)


@router.put("/profiles/{profile_id}/rules/{rule_id}")
def change_rule(profile_id: int, rule_id: int, new: RuleInput, session: DbSession) -> ProfileDetail:
    profile = get_profile(session, profile_id)
    rule, changed = _rule(profile, rule_id), make_rule(new)
    for column in _RULE_COLUMNS:
        setattr(rule, column, getattr(changed, column))
    return save_rules(session, profile)


@router.delete("/profiles/{profile_id}/rules/{rule_id}")
def delete_rule(profile_id: int, rule_id: int, session: DbSession) -> ProfileDetail:
    profile = get_profile(session, profile_id)
    profile.rules.remove(_rule(profile, rule_id))
    return save_rules(session, profile)


# --- Belge ----------------------------------------------------------------------------------


@router.put("/documents/{document_id}/profile")
def choose_profile(document_id: int, choice: ProfileChoice, session: DbSession) -> DocumentDetail:
    """Belgenin hangi kurumun kurallarıyla denetleneceğini seçer."""
    document = get_document(session, document_id)
    if choice.profile_id is not None:
        get_profile(session, choice.profile_id)
    document.profile_id = choice.profile_id
    refresh_rules(session, document)
    session.commit()
    return document_detail(session, document)


@router.get("/documents/{document_id}/rule-report")
def read_report(document_id: int, session: DbSession, profile_id: int | None = None) -> RuleReport:
    """Profil verilmezse belgede seçili olan kullanılır. Karşılaştırma için başka profil verilir."""
    document = get_document(session, document_id)
    wanted = profile_id if profile_id is not None else document.profile_id
    if wanted is None:
        raise HTTPException(422, "Önce bir kurum seçin.")
    profile = get_profile(session, wanted)
    results = [
        _result(rule, outcome)
        for rule, _, outcome in check_rules(rule_context(session, document), profile)
    ]
    counts = {status: sum(r.status == status for r in results) for status in RuleStatus}
    return RuleReport(
        profile_id=profile.id,
        profile_name=profile.name,
        passed=counts[RuleStatus.PASSED],
        failed=counts[RuleStatus.FAILED],
        not_checked=counts[RuleStatus.NOT_CHECKED],
        results=results,
    )


@router.post("/documents/{document_id}/rule-test")
def test_rule(document_id: int, new: RuleInput, session: DbSession) -> RuleResult:
    """Kuralı kaydetmeden belgede dener."""
    document = get_document(session, document_id)
    rule = make_rule(new)
    parsed = parse_rule(RuleType(rule.rule_type), rule.params, rule.scope)
    outcome = parsed.check(rule_context(session, document), rule.scope)
    return _result(rule, outcome)


# --- Yardımcılar ----------------------------------------------------------------------------

_RULE_COLUMNS = (
    "name",
    "rule_type",
    "params",
    "scope",
    "severity",
    "source_clause",
    "is_active",
)


def get_profile(session: Session, profile_id: int) -> InstitutionProfile:
    profile = session.get(InstitutionProfile, profile_id)
    if profile is None:
        raise HTTPException(404, "Kurum profili bulunamadı.")
    return profile


def _rule(profile: InstitutionProfile, rule_id: int) -> Rule:
    rule = next((rule for rule in profile.rules if rule.id == rule_id), None)
    if rule is None:
        raise HTTPException(404, "Kural bulunamadı.")
    return rule


def make_rule(new: RuleInput) -> Rule:
    try:
        parsed = parse_rule(new.rule_type, new.params, new.scope)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return Rule(
        name=new.name.strip() or parsed.describe(new.scope)[:200],
        rule_type=new.rule_type,
        params=parsed.model_dump(exclude_none=True),
        scope=new.scope,
        severity=new.severity,
        source_clause=(new.source_clause or "").strip() or None,
        is_active=new.is_active,
    )


def save_rules(session: Session, profile: InstitutionProfile) -> ProfileDetail:
    # Bu profili kullanan belgeler bir sonraki açılışta yeniden denetlenir.
    forget_rule_results(session, profile.id)
    session.commit()
    return _detail(profile)


def _check_name(session: Session, name: str, except_id: int | None = None) -> None:
    if not name:
        raise HTTPException(422, "Kurumun adını yazın.")
    owner = _owner(session, name)
    if owner is not None and owner != except_id:
        raise HTTPException(409, "Bu adla bir kurum profili zaten var.")


def _owner(session: Session, name: str) -> int | None:
    return session.scalar(select(InstitutionProfile.id).where(InstitutionProfile.name == name))


def _free_name(session: Session, name: str) -> str:
    candidate, number = name, 2
    while _owner(session, candidate) is not None:
        candidate, number = f"{name} {number}", number + 1
    return candidate


def _summary(profile: InstitutionProfile) -> dict[str, Any]:
    return {
        "id": profile.id,
        "name": profile.name,
        "description": profile.description,
        "rule_count": len(profile.rules),
        "active_count": sum(rule.is_active for rule in profile.rules),
    }


def _detail(profile: InstitutionProfile) -> ProfileDetail:
    rules = [
        RuleView(
            id=rule.id,
            description=parse_rule(RuleType(rule.rule_type), rule.params, rule.scope).describe(
                rule.scope
            ),
            **{column: getattr(rule, column) for column in _RULE_COLUMNS},
        )
        for rule in sorted(profile.rules, key=lambda rule: rule.id)
    ]
    return ProfileDetail(**_summary(profile), rules=rules)


def _result(rule: Rule, outcome: Outcome) -> RuleResult:
    parsed = parse_rule(RuleType(rule.rule_type), rule.params, rule.scope)
    return RuleResult(
        rule_id=rule.id,
        name=rule.name,
        rule_type=rule.rule_type,
        severity=rule.severity,
        source_clause=rule.source_clause,
        description=parsed.describe(rule.scope),
        topic=parsed.topic(rule.scope),
        status=outcome.status,
        method=rule_method(rule),
        needs_ai=outcome.needs_ai,
        message=outcome.message,
        details=outcome.details,
        places=[TextPlace(start=start, end=end) for start, end in outcome.places],
    )
