from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import PurePosixPath, PureWindowsPath
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile
from pydantic import AfterValidator, BaseModel, ConfigDict, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..analyzers.rules import required_sections
from ..analyzers.service import DOCX_TYPE, latest_run, refresh_audits, refresh_rules
from ..db import get_session
from ..documents.blocks import ParsedFile, UnreadableDocument
from ..documents.docx_reader import read_docx
from ..documents.headings import SectionRole
from ..documents.pdf_reader import read_pdf
from ..documents.structure import (
    SectionMark,
    add_mark,
    build,
    detect_language,
    line_range,
    make_segments,
    remove_mark,
    word_count,
)
from ..models import (
    AnalysisModule,
    Document,
    DocumentFile,
    InstitutionProfile,
    Segment,
    SegmentKind,
    TextView,
)
from .audit_view import AuditView, audit_view

router = APIRouter(prefix="/documents", tags=["belgeler"])
DbSession = Annotated[Session, Depends(get_session)]

MAX_FILE_SIZE = 20 * 1024 * 1024


# SQLite saat dilimini saklamaz. Belirtilmezse tarayıcı UTC saati yerel saat sanır.
UtcDatetime = Annotated[
    datetime, AfterValidator(lambda value: value if value.tzinfo else value.replace(tzinfo=UTC))
]


class DocumentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    filename: str
    created_at: UtcDatetime


class TextRange(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    start: int
    end: int


class SectionView(TextRange):
    heading: str | None
    role: str | None
    level: int
    # Alt bölümler dahil, başlıklar hariç
    word_count: int
    paragraphs: list[TextRange]
    ignored: list[TextRange]


class RequiredSectionView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    section: str
    start: int | None


class DocumentDetail(DocumentSummary):
    # Belgenin adının metindeki satırı. Ad elle yazıldıysa veya bulunamadıysa boştur.
    title_range: TextRange | None
    # Yanlışsa ad belgede bulunamamış, yerine dosya adı konmuştur.
    title_found: bool
    text: str
    language: str | None
    page_count: int | None
    warnings: list[str]
    external_ai_consent: bool
    text_view: TextView
    profile_id: int | None
    # Seçilen kurumun zorunlu bölümleri; kurum seçilmediyse boştur.
    required_sections: list[RequiredSectionView]
    sections: list[SectionView]
    audit: AuditView


class DocumentUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=500)
    external_ai_consent: bool | None = None
    text_view: TextView | None = None


class RoleUpdate(BaseModel):
    role: SectionRole | None


class NewSection(BaseModel):
    start: int
    role: SectionRole | None = None
    level: int | None = Field(default=None, ge=1, le=9)


@router.get("")
def list_documents(session: DbSession) -> list[DocumentSummary]:
    rows = session.execute(
        select(Document.id, Document.title, Document.filename, Document.created_at).order_by(
            Document.created_at.desc()
        )
    )
    return [DocumentSummary.model_validate(row) for row in rows]


@dataclass
class ReadUpload:
    filename: str
    media_type: str
    content: bytes
    parsed: ParsedFile


def read_upload(file: UploadFile) -> ReadUpload:
    """Yüklenen Word veya PDF dosyasını okur; okunamıyorsa nedenini söyler."""
    # Tarayıcı bazen dosya yolunu da gönderir; yalnızca ad saklanır.
    filename = PurePosixPath(PureWindowsPath(file.filename or "belge").name).name[-255:]
    data = file.file.read(MAX_FILE_SIZE + 1)
    if len(data) > MAX_FILE_SIZE:
        raise HTTPException(413, f"Dosya en fazla {MAX_FILE_SIZE // 1024 // 1024} MB olabilir.")

    # Türü uzantıya değil içeriğe göre belirle.
    if b"%PDF-" in data[:1024]:
        media_type, reader = "application/pdf", read_pdf
    elif data.startswith(b"PK\x03\x04"):
        media_type, reader = DOCX_TYPE, read_docx
    else:
        raise HTTPException(415, "Yalnızca Word (.docx) ve PDF belgeleri yüklenebilir.")
    try:
        parsed = reader(data)
    except UnreadableDocument as error:
        raise HTTPException(422, str(error)) from error
    return ReadUpload(filename, media_type, data, parsed)


@router.post("", status_code=201)
def upload_document(file: UploadFile, session: DbSession) -> DocumentDetail:
    upload = read_upload(file)
    parsed = upload.parsed
    text, marks = build(parsed.blocks)
    document = Document(
        title=(parsed.title or _fallback_title(upload.filename))[:500],
        filename=upload.filename,
        media_type=upload.media_type,
        language=detect_language(text),
        text=text,
        page_count=parsed.page_count,
        warnings=parsed.warnings,
        file=DocumentFile(content=upload.content),
        segments=make_segments(text, marks),
    )
    session.add(document)
    session.flush()
    refresh_audits(session, document)
    session.commit()
    return document_detail(session, document)


@router.get("/{document_id}")
def read_document(document_id: int, session: DbSession) -> DocumentDetail:
    return document_detail(session, get_document(session, document_id))


@router.get("/{document_id}/file")
def read_original_file(document_id: int, session: DbSession) -> Response:
    """Yüklenen dosyayı olduğu gibi döndürür. PDF tarayıcıda açılır, Word indirilir."""
    document = get_document(session, document_id)
    if document.file is None:
        raise HTTPException(404, "Özgün dosya bulunamadı.")
    disposition = "inline" if document.media_type == "application/pdf" else "attachment"
    return Response(
        document.file.content,
        media_type=document.media_type,
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(document.filename)}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",  # Silinen belge tarayıcı önbelleğinde kalmasın.
        },
    )


@router.patch("/{document_id}")
def update_document(document_id: int, update: DocumentUpdate, session: DbSession) -> DocumentDetail:
    document = get_document(session, document_id)
    for name, value in update.model_dump(exclude_none=True).items():
        setattr(document, name, value)
    if update.title is not None:
        refresh_rules(session, document)
    session.commit()
    return document_detail(session, document)


@router.delete("/{document_id}/title")
def clear_title(document_id: int, session: DbSession) -> DocumentDetail:
    """Yanlış seçilen adı kaldırır. Metindeki satır kalır, yenisi seçilene dek dosya adı görünür."""
    document = get_document(session, document_id)
    document.title = _fallback_title(document.filename)
    refresh_rules(session, document)
    session.commit()
    return document_detail(session, document)


@router.delete("/{document_id}", status_code=204)
def delete_document(document_id: int, session: DbSession) -> None:
    session.delete(get_document(session, document_id))
    session.commit()


# Bölümler kayıt numarasıyla değil başlangıç konumuyla anılır; konum düzeltmeden sonra değişmez.


@router.post("/{document_id}/sections", status_code=201)
def add_section(document_id: int, section: NewSection, session: DbSession) -> DocumentDetail:
    document = get_document(session, document_id)
    marks = _marks(session, document)
    document.ignored_lines = [s for s in document.ignored_lines if s != section.start]
    try:
        add_mark(document.text, marks, section.start, section.role, section.level)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return _replace_sections(session, document, marks)


@router.patch("/{document_id}/sections/{start}")
def change_section_role(
    document_id: int, start: int, update: RoleUpdate, session: DbSession
) -> DocumentDetail:
    document = get_document(session, document_id)
    marks = _marks(session, document)
    _find_mark(marks, start).role = update.role
    return _replace_sections(session, document, marks)


@router.delete("/{document_id}/sections/{start}")
def remove_section(document_id: int, start: int, session: DbSession) -> DocumentDetail:
    document = get_document(session, document_id)
    marks = _marks(session, document)
    remove_mark(marks, _find_mark(marks, start))
    return _replace_sections(session, document, marks)


@router.put("/{document_id}/ignored/{start}")
def ignore_line(document_id: int, start: int, session: DbSession) -> DocumentDetail:
    document = get_document(session, document_id)
    marks = _marks(session, document)
    if line_range(document.text, start) is None:
        raise HTTPException(422, "Yalnızca satırın tamamı yok sayılabilir.")
    if any(mark.start == start and mark.heading is not None for mark in marks):
        raise HTTPException(422, "Bu satır bir bölüm başlığı. Önce normal metin yapın.")
    document.ignored_lines = sorted({*document.ignored_lines, start})
    return _replace_sections(session, document, marks)


@router.delete("/{document_id}/ignored/{start}")
def restore_line(document_id: int, start: int, session: DbSession) -> DocumentDetail:
    document = get_document(session, document_id)
    document.ignored_lines = [s for s in document.ignored_lines if s != start]
    return _replace_sections(session, document, _marks(session, document))


def _fallback_title(filename: str) -> str:
    return PurePosixPath(filename).stem[:500]


def get_document(session: Session, document_id: int) -> Document:
    document = session.get(Document, document_id)
    if document is None:
        raise HTTPException(404, "Belge bulunamadı.")
    # Başlık denetiminden önce yüklenmiş belge ilk açılışta denetlenir.
    if latest_run(session, document_id, AnalysisModule.HEADINGS) is None:
        refresh_audits(session, document)
        session.commit()
    # Kurumun kuralları değiştiyse eski sonuç silinmiştir.
    elif document.profile_id and latest_run(session, document_id, AnalysisModule.RULES) is None:
        refresh_rules(session, document)
        session.commit()
    return document


def _sections(session: Session, document: Document) -> list[Segment]:
    query = (
        select(Segment)
        .where(Segment.document_id == document.id, Segment.kind == SegmentKind.SECTION)
        .order_by(Segment.start)
    )
    return list(session.scalars(query))


def _marks(session: Session, document: Document) -> list[SectionMark]:
    return [
        SectionMark(s.start, s.heading, s.role, s.level or 1) for s in _sections(session, document)
    ]


def _find_mark(marks: list[SectionMark], start: int) -> SectionMark:
    mark = next((mark for mark in marks if mark.start == start), None)
    if mark is None:
        raise HTTPException(404, "Bölüm bulunamadı.")
    return mark


def _replace_sections(
    session: Session, document: Document, marks: list[SectionMark]
) -> DocumentDetail:
    session.execute(delete(Segment).where(Segment.document_id == document.id))
    segments = make_segments(document.text, marks, document.ignored_lines)
    for segment in segments:
        segment.document_id = document.id
    session.add_all(segments)
    session.flush()
    refresh_audits(session, document)
    session.commit()
    return document_detail(session, document)


def document_detail(session: Session, document: Document) -> DocumentDetail:
    query = (
        select(Segment.parent_id, Segment.start, Segment.end)
        .where(Segment.document_id == document.id, Segment.kind == SegmentKind.PARAGRAPH)
        .order_by(Segment.start)
    )
    paragraphs: dict[int | None, list[TextRange]] = {}
    for parent_id, start, end in session.execute(query):
        paragraphs.setdefault(parent_id, []).append(TextRange(start=start, end=end))

    sections = _sections(session, document)
    own_counts = [
        sum(word_count(document.text[p.start : p.end]) for p in paragraphs.get(section.id, []))
        for section in sections
    ]
    ignored = [
        TextRange(start=found[0], end=found[1])
        for start in document.ignored_lines
        if (found := line_range(document.text, start))
    ]
    title_range = next(
        (
            p
            for section in sections
            for p in paragraphs.get(section.id, [])
            if document.text[p.start : p.end][:500] == document.title
            and line_range(document.text, p.start)
        ),
        None,
    )
    views = []
    for index, section in enumerate(sections):
        level = section.level or 1
        total = own_counts[index]
        for following, count in zip(sections[index + 1 :], own_counts[index + 1 :], strict=True):
            if (following.level or 1) <= level:
                break
            total += count
        views.append(
            SectionView(
                start=section.start,
                end=section.end,
                heading=section.heading,
                role=section.role,
                level=level,
                word_count=total,
                paragraphs=paragraphs.get(section.id, []),
                ignored=[r for r in ignored if section.start <= r.start <= section.end],
            )
        )
    profile = session.get(InstitutionProfile, document.profile_id) if document.profile_id else None
    return DocumentDetail(
        id=document.id,
        title=document.title,
        filename=document.filename,
        created_at=document.created_at,
        title_range=title_range,
        title_found=title_range is not None or document.title != _fallback_title(document.filename),
        text=document.text,
        language=document.language,
        page_count=document.page_count,
        warnings=document.warnings,
        external_ai_consent=document.external_ai_consent,
        text_view=document.text_view,
        profile_id=document.profile_id,
        required_sections=[
            RequiredSectionView.model_validate(item)
            for item in required_sections(profile.rules if profile else [], sections)
        ],
        sections=views,
        audit=audit_view(session, document),
    )
