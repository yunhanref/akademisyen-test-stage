"""Belge paneli ve denetim raporu. Alınmış sonuçları toplar, dışarı hiçbir şey göndermez."""

from dataclasses import dataclass, field
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..analyzers.references import short_label
from ..analyzers.rules import RuleContext, RuleStatus
from ..analyzers.service import check_rules, latest_run, rule_context, rule_findings
from ..documents.headings import SectionRole
from ..documents.structure import word_count
from ..models import (
    AiAnswer,
    AnalysisModule,
    AnalysisRun,
    Document,
    Finding,
    FindingMethod,
    InstitutionProfile,
    RunStatus,
    Severity,
    VerificationStatus,
)
from .ai import task_summary
from .ai_usage import UsageView, usage_view
from .claims import claims_view, load_claims
from .documents import DbSession, get_document

router = APIRouter(prefix="/documents/{document_id}", tags=["belge paneli"])

CheckKey = Literal["headings", "citations", "references", "rules", "ai", "claims"]
CheckStatus = Literal[
    "done",
    "running",
    # Bir kısmı yapıldı
    "partial",
    # Kullanıcı başlatmadı
    "not_run",
    # Belgede denetlenecek şey yok
    "unavailable",
]


class CheckView(BaseModel):
    key: CheckKey
    status: CheckStatus
    # Sayılabilen denetimlerde ilerleme; öbürlerinde ikisi de sıfırdır.
    done: int
    total: int
    # Yapılmadıysa veya yarıda kaldıysa nedeni
    note: str


class OverviewFinding(BaseModel):
    check: CheckKey
    code: str
    severity: Severity
    method: FindingMethod
    message: str
    suggestion: str | None
    evidence: dict[str, Any]
    start: int | None
    end: int | None


class UndecidedView(BaseModel):
    """Karar verilemeyen sonuç. Sorun sayılmaz."""

    check: CheckKey
    message: str
    start: int | None = None
    end: int | None = None


class OverviewView(BaseModel):
    word_count: int
    profile_name: str | None
    # Yanıtı kullanılan yapay zekâ modelleri
    models: list[str]
    checks: list[CheckView]
    findings: list[OverviewFinding]
    undecided: list[UndecidedView]
    usage: UsageView


@dataclass
class _Results:
    checks: list[CheckView] = field(default_factory=list)
    findings: list[OverviewFinding] = field(default_factory=list)
    undecided: list[UndecidedView] = field(default_factory=list)

    def check(
        self, key: CheckKey, status: CheckStatus, note: str = "", done: int = 0, total: int = 0
    ) -> None:
        self.checks.append(CheckView(key=key, status=status, note=note, done=done, total=total))

    def stored(self, check: CheckKey, findings: list[Finding]) -> None:
        columns = [name for name in OverviewFinding.model_fields if name != "check"]
        self.findings += [
            OverviewFinding(check=check, **{name: getattr(item, name) for name in columns})
            for item in findings
        ]


@router.get("/overview")
def read_overview(document_id: int, session: DbSession) -> OverviewView:
    document = get_document(session, document_id)
    context = rule_context(session, document)
    results = _Results()
    _local(session, document, context, results)
    _references(session, document, results)
    profile = session.get(InstitutionProfile, document.profile_id) if document.profile_id else None
    _rules(context, profile, results)
    _ai(context, results)
    _claims(document, context, results)

    order = {severity: index for index, severity in enumerate(Severity)}
    end = len(document.text)
    findings = {}
    for item in sorted(
        results.findings,
        key=lambda item: (order[item.severity], end if item.start is None else item.start),
    ):
        # Bölümü ve alt bölümü ayrı ayrı sorulan metinde aynı sonuç iki kez gelebilir.
        findings.setdefault((item.code, item.start, item.message), item)
    models = select(AiAnswer.model).where(AiAnswer.document_id == document.id).distinct()
    return OverviewView(
        word_count=word_count(document.text),
        profile_name=profile.name if profile else None,
        models=sorted(session.scalars(models)),
        checks=results.checks,
        findings=list(findings.values()),
        undecided=results.undecided,
        usage=usage_view(document, context),
    )


def _run_findings(run: AnalysisRun | None) -> list[Finding]:
    return list(run.findings) if run else []


def _local(session: Session, document: Document, context: RuleContext, results: _Results) -> None:
    """Belge yüklenince kendiliğinden yapılan denetimler"""
    headings = latest_run(session, document.id, AnalysisModule.HEADINGS)
    results.stored("headings", _run_findings(headings))
    if any(section.heading for section in context.sections):
        results.check("headings", "done")
    else:
        results.check("headings", "unavailable", "Belgede bölüm başlığı bulunamadı.")

    citations = latest_run(session, document.id, AnalysisModule.CITATIONS)
    results.stored("citations", _run_findings(citations))
    if document.references:
        results.check("citations", "done")
    elif any(section.role == SectionRole.REFERENCES for section in context.sections):
        results.check("citations", "unavailable", "Kaynakça bölümünde kayıt bulunamadı.")
    else:
        results.check("citations", "unavailable", "Kaynakça bölümü bulunamadı.")


def _references(session: Session, document: Document, results: _Results) -> None:
    run = latest_run(session, document.id, AnalysisModule.REFERENCES)
    total = len(document.references)
    if not total:
        results.check("references", "unavailable", "Doğrulanacak kaynakça kaydı yok.")
        return
    if run is None:
        results.check("references", "not_run", total=total)
        return
    results.stored("references", _run_findings(run))
    if run.status == RunStatus.RUNNING:
        results.check("references", "running", done=run.done, total=run.total)
        return
    unchecked = [
        r for r in document.references if r.verification_status == VerificationStatus.UNCHECKED
    ]
    for reference in unchecked:
        label = short_label(reference.fields, reference.raw_text, reference.number)
        results.undecided.append(
            UndecidedView(
                check="references",
                message=f"{label} kontrol edilemedi. {reference.verification.get('note') or ''}",
                start=reference.start,
                end=reference.end,
            )
        )
    note = run.error or ("Bazı kaynaklar kontrol edilemedi." if unchecked else "")
    status = "partial" if note else "done"
    results.check("references", status, note, total - len(unchecked), total)


def _rules(context: RuleContext, profile: InstitutionProfile | None, results: _Results) -> None:
    if profile is None:
        results.check("rules", "not_run", "Kurum seçilmedi.")
        return
    outcomes = check_rules(context, profile)
    results.stored("rules", rule_findings(profile, outcomes))
    waiting = 0
    for rule, _, outcome in outcomes:
        if outcome.needs_ai:
            waiting += 1
        elif outcome.status == RuleStatus.NOT_CHECKED:
            results.undecided.append(
                UndecidedView(check="rules", message=f"{rule.name}: {outcome.message}")
            )
    total = len(outcomes)
    if not total:
        results.check("rules", "unavailable", "Kurumun etkin kuralı yok.")
    elif waiting:
        note = "Yapay zekâ gerektiren kurallar sorulmadı."
        results.check("rules", "partial", note, total - waiting, total)
    else:
        results.check("rules", "done", done=total, total=total)


def _ai(context: RuleContext, results: _Results) -> None:
    summary = task_summary(context)
    for key, label, item in summary.items:
        start, end = (item.place.start, item.place.end) if item.place else (None, None)
        message = f"{item.title}: {item.note}"
        if item.status == "unclear":
            view = UndecidedView(check="ai", message=message, start=start, end=end)
            if view not in results.undecided:
                results.undecided.append(view)
        elif item.status == "problem":
            results.findings.append(
                OverviewFinding(
                    check="ai",
                    code=f"ai_{key}",
                    # Model yanılabildiği için yapay zekâ yorumu hiçbir zaman "önemli" sayılmaz.
                    severity=Severity.LOW if key == "language" else Severity.MEDIUM,
                    method=FindingMethod.AI_INTERPRETATION,
                    message=message,
                    suggestion=None,
                    evidence={"scope": f"İncelenen bölüm: {label}"},
                    start=start,
                    end=end,
                )
            )
    results.undecided += [
        UndecidedView(
            check="ai", message=f"“{label}” tek istekte sorulamayacak kadar uzun, incelenmedi."
        )
        for label in dict.fromkeys(summary.too_long)
    ]
    _progress(results, "ai", summary.done, summary.total, bool(summary.items))


def _claims(document: Document, context: RuleContext, results: _Results) -> None:
    view = claims_view(load_claims(document, context))
    waiting = 0
    for pair in view.pairs:
        if pair.status in ("waiting", "unchecked"):
            waiting += 1
        if pair.status in ("contradicts", "partial"):
            against = pair.status == "contradicts"
            verdict = "kaynağıyla çelişiyor olabilir" if against else "kısmen destekleniyor"
            results.findings.append(
                OverviewFinding(
                    check="claims",
                    code=f"claim_{pair.status}",
                    severity=Severity.MEDIUM if against else Severity.LOW,
                    method=FindingMethod.AI_INTERPRETATION,
                    message=f"Cümle {verdict}: {pair.label}.",
                    suggestion="Kaynağın tam metnini okuyun, gerekirse cümleyi veya atfı düzeltin.",
                    evidence={"note": pair.reason, "quote": pair.quote, "url": pair.url},
                    start=pair.start,
                    end=pair.end,
                )
            )
        elif pair.status in ("not_assessable", "unchecked"):
            results.undecided.append(
                UndecidedView(
                    check="claims",
                    message=f"{pair.label}: {pair.reason}",
                    start=pair.start,
                    end=pair.end,
                )
            )
    results.findings += [
        OverviewFinding(
            check="claims",
            code="claim_uncited",
            severity=Severity.LOW,
            method=FindingMethod.AI_INTERPRETATION,
            message="Kaynak gerektirebilecek bir iddiada atıf yok.",
            suggestion="Bilgi başka bir çalışmadan geliyorsa kaynağını ekleyin.",
            evidence={"note": item.reason},
            start=item.start,
            end=item.end,
        )
        for item in view.uncited
    ]
    total = len(view.pairs) + view.chunks
    _progress(results, "claims", total - waiting - (view.chunks - view.searched), total)


def _progress(
    results: _Results, key: CheckKey, done: int, total: int, started: bool = False
) -> None:
    """Yapay zekâya sorulan denetimler: kaç sorunun yanıtı alınmış?"""
    if not total and not started:
        results.check(key, "unavailable", "Belgede denetlenecek bölüm bulunamadı.")
    elif done == total:
        results.check(key, "done", done=done, total=total)
    else:
        status = "partial" if done or started else "not_run"
        results.check(key, status, done=done, total=total)
