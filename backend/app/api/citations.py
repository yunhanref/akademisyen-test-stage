"""Künye doğrulama ve stil dönüşümü."""

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from pydantic import BaseModel

from ..analyzers.conversion import CitationStyle, convert
from ..analyzers.service import run_audit, run_verification, start_verification
from .audit_view import AuditView, audit_view
from .documents import DbSession, TextRange, get_document

router = APIRouter(prefix="/documents/{document_id}", tags=["kaynakça"])


class TextPart(BaseModel):
    text: str
    italic: bool


class ConvertedReferenceView(TextRange):
    number: int | None
    parts: list[TextPart]
    missing: list[str]
    converted: bool


class ConvertedCitationView(TextRange):
    original: str
    text: str
    converted: bool


class ConversionView(BaseModel):
    style: CitationStyle
    references: list[ConvertedReferenceView]
    citations: list[ConvertedCitationView]


@router.get("/audit")
def read_audit(document_id: int, session: DbSession) -> AuditView:
    return audit_view(session, get_document(session, document_id))


@router.post("/verification", status_code=202)
def verify_references(
    document_id: int, request: Request, tasks: BackgroundTasks, session: DbSession
) -> AuditView:
    """Künyeleri Crossref ve OpenAlex'te arar. Belge metni gönderilmez."""
    document = get_document(session, document_id)
    if not document.references:
        raise HTTPException(422, "Doğrulanacak kaynakça kaydı yok.")
    if run := start_verification(session, document):
        state = request.app.state
        tasks.add_task(run_verification, state.engine, run.id, state.make_source_client)
    return audit_view(session, document)


@router.get("/conversion")
def convert_style(document_id: int, style: CitationStyle, session: DbSession) -> ConversionView:
    document = get_document(session, document_id)
    audit = run_audit(session, document)
    if not audit.references:
        raise HTTPException(422, "Dönüştürülecek kaynakça kaydı yok.")
    result = convert(audit.references, audit.citations, style, document.language)
    return ConversionView(
        style=style,
        references=[
            ConvertedReferenceView(
                start=item.reference.start,
                end=item.reference.end,
                number=item.number,
                parts=[TextPart(text=text, italic=italic) for text, italic in item.parts],
                missing=item.missing,
                converted=item.converted,
            )
            for item in result.references
        ],
        citations=[
            ConvertedCitationView(
                start=item.citation.start,
                end=item.citation.end,
                original=item.citation.raw_text,
                text=item.text,
                converted=item.converted,
            )
            for item in result.citations
        ],
    )
