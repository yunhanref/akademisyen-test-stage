"""Denetim sonuçlarını veritabanına yazar."""

import logging
from collections.abc import Callable

from sqlalchemy import Engine, delete, select, update
from sqlalchemy.orm import Session

from ..documents.docx_format import measure
from ..models import (
    AiAnswer,
    AnalysisModule,
    AnalysisRun,
    Document,
    Finding,
    FindingMethod,
    InstitutionProfile,
    InTextCitation,
    Reference,
    Rule,
    RunStatus,
    Segment,
    Severity,
    VerificationStatus,
)
from ..sources import SourceClient
from .audit import CitationAudit, audit_citations
from .headings import audit_headings
from .references import short_label
from .rules import Outcome, RuleContext, RuleStatus, RuleType, parse_rule
from .verification import UNREACHABLE, verify

logger = logging.getLogger(__name__)


DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _segments(session: Session, document: Document) -> list[Segment]:
    query = select(Segment).where(Segment.document_id == document.id).order_by(Segment.start)
    return list(session.scalars(query))


def run_audit(session: Session, document: Document) -> CitationAudit:
    return audit_citations(document.text, _segments(session, document))


def refresh_audits(session: Session, document: Document) -> None:
    """İnternet gerektirmeyen denetimleri baştan yapar."""
    session.flush()
    session.expire(document)
    segments = _segments(session, document)
    is_word = document.media_type == DOCX_TYPE
    _replace_run(
        session, document, AnalysisModule.HEADINGS, audit_headings(segments, check_levels=is_word)
    )
    _refresh_citations(session, document, audit_citations(document.text, segments))
    refresh_rules(session, document)


def _replace_run(
    session: Session, document: Document, module: AnalysisModule, findings: list[Finding]
) -> None:
    session.execute(
        delete(AnalysisRun).where(
            AnalysisRun.document_id == document.id, AnalysisRun.module == module
        )
    )
    session.add(
        AnalysisRun(
            document_id=document.id, module=module, status=RunStatus.COMPLETED, findings=findings
        )
    )


# --- Kurum kuralları ----------------------------------------------------------------------


def rule_context(session: Session, document: Document) -> RuleContext:
    segments = _segments(session, document)
    audit = audit_citations(document.text, segments)
    content = document.file.content if document.file else None
    is_word = document.media_type == DOCX_TYPE and content is not None
    return RuleContext(
        text=document.text,
        title=document.title,
        segments=segments,
        citations=audit.citations,
        references=audit.references,
        measure=(lambda: measure(content, document.text)) if is_word else None,
        ai_answers={
            row.fingerprint: row.answer
            for row in session.scalars(select(AiAnswer).where(AiAnswer.document_id == document.id))
        },
    )


def check_rules(
    context: RuleContext, profile: InstitutionProfile
) -> list[tuple[Rule, str, Outcome]]:
    """Etkin kuralları sırayla dener; her kural için okunur açıklamayı ve sonucu verir."""
    results = []
    for rule in sorted(profile.rules, key=lambda rule: rule.id):
        if not rule.is_active:
            continue
        parsed = parse_rule(RuleType(rule.rule_type), rule.params, rule.scope)
        results.append((rule, parsed.describe(rule.scope), parsed.check(context, rule.scope)))
    return results


def rule_method(rule: Rule) -> FindingMethod:
    if rule.rule_type == RuleType.AI_CHECK:
        return FindingMethod.AI_INTERPRETATION
    return FindingMethod.DETERMINISTIC


def refresh_rules(session: Session, document: Document) -> None:
    """Uyulmayan kuralları bulgu olarak yazar. Kurum seçilmediyse eski sonuç silinir."""
    session.execute(
        delete(AnalysisRun).where(
            AnalysisRun.document_id == document.id, AnalysisRun.module == AnalysisModule.RULES
        )
    )
    profile = session.get(InstitutionProfile, document.profile_id) if document.profile_id else None
    if profile is None:
        return
    findings = rule_findings(profile, check_rules(rule_context(session, document), profile))
    session.add(
        AnalysisRun(
            document_id=document.id,
            profile_id=profile.id,
            module=AnalysisModule.RULES,
            status=RunStatus.COMPLETED,
            findings=findings,
        )
    )
    session.flush()


def rule_findings(
    profile: InstitutionProfile, results: list[tuple[Rule, str, Outcome]]
) -> list[Finding]:
    """Uyulmayan kuralların bulguları. Önem derecesi kurumun kuralında yazandır."""
    return [
        Finding(
            code=f"rule_{rule.rule_type}",
            severity=rule.severity,
            method=rule_method(rule),
            message=outcome.message,
            evidence={
                "profile": profile.name,
                "rule_id": rule.id,
                "rule": description,
                "clause": rule.source_clause,
                "details": outcome.details,
                "places": outcome.places,
            },
            start=outcome.places[0][0] if outcome.places else None,
            end=outcome.places[0][1] if outcome.places else None,
        )
        for rule, description, outcome in results
        if outcome.status == RuleStatus.FAILED
    ]


def forget_rule_results(session: Session, profile_id: int) -> None:
    session.execute(
        delete(AnalysisRun).where(
            AnalysisRun.profile_id == profile_id, AnalysisRun.module == AnalysisModule.RULES
        )
    )


def _refresh_citations(session: Session, document: Document, audit: CitationAudit) -> None:
    """Değişmeyen kayıtların doğrulama sonucu korunur."""
    known: dict[str, list[Reference]] = {}
    for reference in document.references:
        known.setdefault(reference.raw_text, []).append(reference)
    rows: dict[int, Reference] = {}
    for position, entry in enumerate(audit.references, start=1):
        same = known.get(entry.raw_text)
        row = same.pop(0) if same else Reference(raw_text=entry.raw_text)
        row.position, row.number = position, entry.number
        row.start, row.end, row.fields = entry.start, entry.end, entry.fields
        rows[id(entry)] = row
    document.references = list(rows.values())
    document.citations = [
        InTextCitation(
            raw_text=citation.raw_text,
            citation_format=citation.format,
            start=citation.start,
            end=citation.end,
        )
        for citation in audit.citations
    ]
    for row, citation in zip(document.citations, audit.citations, strict=True):
        matches = (rows[id(entry)] for target in citation.targets for entry in target.matches)
        row.references = list(dict.fromkeys(matches))
    _replace_run(session, document, AnalysisModule.CITATIONS, audit.findings)
    session.flush()
    if run := latest_run(session, document.id, AnalysisModule.REFERENCES):
        _write_verification_findings(session, run)


def latest_run(session: Session, document_id: int, module: AnalysisModule) -> AnalysisRun | None:
    return session.scalars(
        select(AnalysisRun)
        .where(AnalysisRun.document_id == document_id, AnalysisRun.module == module)
        .order_by(AnalysisRun.id.desc())
        .limit(1)
    ).first()


# --- Künye doğrulama ----------------------------------------------------------------------


def start_verification(session: Session, document: Document) -> AnalysisRun | None:
    """Yeni çalışma oluşturur. Sürmekte olan varsa `None` döner."""
    previous = latest_run(session, document.id, AnalysisModule.REFERENCES)
    if previous and previous.status == RunStatus.RUNNING:
        return None
    if previous:
        session.delete(previous)
    run = AnalysisRun(
        document_id=document.id,
        module=AnalysisModule.REFERENCES,
        status=RunStatus.RUNNING,
        total=len(_waiting(document.references)),
    )
    session.add(run)
    session.commit()
    return run


def _waiting(references: list[Reference]) -> list[Reference]:
    """Önce kontrol edilemeyenler; hepsi kontrol edildiyse baştan."""
    unchecked = [r for r in references if r.verification_status == VerificationStatus.UNCHECKED]
    return unchecked or list(references)


def run_verification(engine: Engine, run_id: int, make_client: Callable[[], SourceClient]) -> None:
    """Arka planda çalışır. Her kaydı ayrı yazar; ilerleme ekranda görünür."""
    with Session(engine) as session:
        run = session.get(AnalysisRun, run_id)
        document = session.get(Document, run.document_id) if run else None
        if run is None or document is None:
            return
        try:
            ids = [reference.id for reference in _waiting(document.references)]
            with make_client() as client:
                for reference_id in ids:
                    reference = session.get(Reference, reference_id)
                    fields = dict(reference.fields) if reference else None
                    # Sorgu sürerken veritabanı kilitli kalmasın.
                    session.commit()
                    result = verify(fields, client) if fields is not None else None
                    if not _store(session, run_id, reference_id, result):
                        return
            run = session.get(AnalysisRun, run_id, populate_existing=True)
            if run:
                run.status = RunStatus.COMPLETED
                _write_verification_findings(session, run)
                session.commit()
        except Exception:
            logger.exception("Künye doğrulama tamamlanamadı")
            session.rollback()
            session.execute(
                update(AnalysisRun)
                .where(AnalysisRun.id == run_id)
                .values(status=RunStatus.FAILED, error="Doğrulama beklenmedik bir hatayla durdu.")
            )
            session.commit()


def _store(session: Session, run_id: int, reference_id: int, result) -> bool:
    """Belge bu sırada silindiyse `False` döner."""
    run = session.get(AnalysisRun, run_id, populate_existing=True)
    if run is None:
        return False
    run.done += 1
    reference = session.get(Reference, reference_id, populate_existing=True)
    # Kaynağa ulaşılamadıysa önceki sonuç silinmez.
    keep = (
        result is not None and result.note == UNREACHABLE and reference and reference.verification
    )
    if reference and result and not keep:
        reference.verification_status = result.status
        reference.verification = result.as_dict()
    session.commit()
    return True


def fail_interrupted_runs(engine: Engine) -> None:
    """Sunucu kapanınca yarıda kalan çalışma sonsuza dek "sürüyor" görünmesin."""
    with Session(engine) as session:
        session.execute(
            update(AnalysisRun)
            .where(AnalysisRun.status == RunStatus.RUNNING)
            .values(status=RunStatus.FAILED, error="Sunucu kapandığı için doğrulama yarıda kaldı.")
        )
        session.commit()


def _write_verification_findings(session: Session, run: AnalysisRun) -> None:
    references = session.scalars(
        select(Reference)
        .where(Reference.document_id == run.document_id)
        .order_by(Reference.position)
    )
    run.findings = [f for reference in references for f in _verification_findings(reference)]


def _verification_findings(reference: Reference) -> list[Finding]:
    result = reference.verification
    if not result:
        return []
    label = short_label(reference.fields, reference.raw_text, reference.number)
    findings = []

    def add(code: str, severity: Severity, message: str, suggestion: str) -> None:
        findings.append(
            Finding(
                code=code,
                severity=severity,
                method=FindingMethod.DATA_SOURCE,
                message=message,
                suggestion=suggestion,
                evidence={"reference_id": reference.id, **result},
                start=reference.start,
                end=reference.end,
            )
        )

    if result["retracted"]:
        add(
            "reference_retracted",
            Severity.HIGH,
            f"{label} geri çekilmiş bir yayın.",
            "Geri çekme duyurusunu okuyun. Atfı çıkarın veya yayının geri çekildiğini "
            "metinde belirtin.",
        )
    if result["doi_unregistered"]:
        add(
            "reference_doi_unregistered",
            Severity.HIGH,
            f"{label} kaydındaki DOI kayıtlı değil.",
            "DOI'yi özgün yayından kontrol edin. Yayını bulamıyorsanız bu kaynağı kullanmayın.",
        )
    elif reference.verification_status == VerificationStatus.NOT_FOUND:
        add(
            "reference_not_found",
            Severity.INFO,
            f"{label} Crossref ve OpenAlex'te bulunamadı.",
            "Kaynağın varlığını yayıncıdan veya kütüphane kataloğundan kontrol edin.",
        )
    if reference.verification_status == VerificationStatus.MISMATCH:
        add(
            "reference_mismatch",
            Severity.MEDIUM,
            f"{label} kaydındaki bilgiler {result['source']} kaydından farklı.",
            "Farkları özgün yayınla karşılaştırın, yanlış olanı düzeltin.",
        )
    return findings
