"""Atıf denetiminin arayüze giden görünümü."""

from typing import Any

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..analyzers.references import FIELD_LABELS, missing_fields, short_label
from ..documents.headings import SectionRole
from ..models import (
    AnalysisModule,
    AnalysisRun,
    Document,
    Finding,
    FindingMethod,
    InTextCitation,
    RunStatus,
    Segment,
    Severity,
    VerificationStatus,
)


class CitationView(BaseModel):
    start: int
    end: int
    # Kaynakçada eşleşen kayıtlar
    references: list[int]


class ReferenceView(BaseModel):
    id: int
    label: str
    start: int
    end: int
    missing: list[str]
    cited: int
    status: VerificationStatus
    verification: dict[str, Any]


class FindingView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    severity: Severity
    method: FindingMethod
    message: str
    suggestion: str | None
    evidence: dict[str, Any]
    start: int | None
    end: int | None


class VerificationRunView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: RunStatus
    done: int
    total: int
    error: str | None


class AuditView(BaseModel):
    # Yanlışsa atıflar kaynakçayla karşılaştırılamamıştır.
    has_bibliography: bool
    citations: list[CitationView]
    references: list[ReferenceView]
    findings: list[FindingView]
    # Künye doğrulama hiç başlatılmadıysa boştur.
    verification: VerificationRunView | None


def audit_view(session: Session, document: Document) -> AuditView:
    citations = session.scalars(
        select(InTextCitation)
        .where(InTextCitation.document_id == document.id)
        .order_by(InTextCitation.start)
        .options(selectinload(InTextCitation.references))
    ).all()
    cited: dict[int, int] = {}
    for citation in citations:
        for reference in citation.references:
            cited[reference.id] = cited.get(reference.id, 0) + 1
    findings = session.scalars(
        select(Finding)
        .join(AnalysisRun)
        .where(AnalysisRun.document_id == document.id)
        .order_by(Finding.start, Finding.id)
    )
    verification = session.scalars(
        select(AnalysisRun).where(
            AnalysisRun.document_id == document.id,
            AnalysisRun.module == AnalysisModule.REFERENCES,
        )
    ).first()
    has_bibliography = session.scalar(
        select(Segment.id)
        .where(Segment.document_id == document.id, Segment.role == SectionRole.REFERENCES)
        .limit(1)
    )
    return AuditView(
        has_bibliography=has_bibliography is not None,
        citations=[
            CitationView(start=c.start, end=c.end, references=[r.id for r in c.references])
            for c in citations
        ],
        references=[
            ReferenceView(
                id=r.id,
                label=short_label(r.fields, r.raw_text, r.number),
                start=r.start,
                end=r.end,
                missing=[FIELD_LABELS[name] for name in missing_fields(r.fields)],
                cited=cited.get(r.id, 0),
                status=r.verification_status,
                verification=r.verification,
            )
            for r in document.references
        ],
        findings=[FindingView.model_validate(f) for f in findings],
        verification=verification and VerificationRunView.model_validate(verification),
    )
