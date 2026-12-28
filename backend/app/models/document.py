"""Belge, bölümleri, kaynakçası ve metin içi atıfları.

Bütün konumlar `Document.text` içindeki karakter aralığıdır: `text[start:end]`.
"""

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, CheckConstraint, Column, ForeignKey, LargeBinary, String, Table, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, enum_column, utc_now
from .enums import SegmentKind, TextView, VerificationStatus

if TYPE_CHECKING:
    from .analysis import AnalysisRun

citation_references = Table(
    "citation_references",
    Base.metadata,
    Column("citation_id", ForeignKey("in_text_citations.id", ondelete="CASCADE"), primary_key=True),
    Column("reference_id", ForeignKey("references.id", ondelete="CASCADE"), primary_key=True),
)


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(500))
    filename: Mapped[str] = mapped_column(String(255))
    media_type: Mapped[str] = mapped_column(String(120))
    language: Mapped[str | None] = mapped_column(String(10))
    text: Mapped[str] = mapped_column(Text, default="")
    page_count: Mapped[int | None]
    # Okuma sırasında alınamayan içerikler; kullanıcıya gösterilir.
    warnings: Mapped[list[str]] = mapped_column(JSON, default=list, server_default="[]")
    # Kullanıcının yok saydığı satırların başlangıcı: dergi adı, sayfa üst bilgisi gibi
    ignored_lines: Mapped[list[int]] = mapped_column(JSON, default=list, server_default="[]")
    # Kullanıcının bu belge için seçtiği atıf stili
    text_view: Mapped[TextView] = mapped_column(
        enum_column(TextView), default=TextView.ORIGINAL, server_default="original"
    )
    # Belgenin denetlendiği kurum profili
    profile_id: Mapped[int | None] = mapped_column(
        ForeignKey("institution_profiles.id", ondelete="SET NULL")
    )
    # Kullanıcı onay vermeden belge metni dış yapay zekâ servisine gönderilmez.
    external_ai_consent: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)

    # Uzun belgede binlerce parça olur; silme işini veritabanı yapar.
    segments: Mapped[list["Segment"]] = relationship(
        cascade="all, delete-orphan", order_by="Segment.start", passive_deletes=True
    )
    file: Mapped["DocumentFile | None"] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )
    references: Mapped[list["Reference"]] = relationship(
        cascade="all, delete-orphan", order_by="Reference.position"
    )
    citations: Mapped[list["InTextCitation"]] = relationship(
        cascade="all, delete-orphan", order_by="InTextCitation.start"
    )
    runs: Mapped[list["AnalysisRun"]] = relationship(cascade="all, delete-orphan")


class DocumentFile(Base):
    """Yüklenen özgün dosya. Yazı tipi ve kenar boşluğu gibi biçim kuralları bundan denetlenir."""

    __tablename__ = "document_files"

    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    content: Mapped[bytes] = mapped_column(LargeBinary)


class Segment(Base):
    """Bölüm, paragraf veya cümle. `parent_id` hiyerarşiyi kurar."""

    __tablename__ = "segments"
    __table_args__ = (CheckConstraint('"start" >= 0 AND "end" >= "start"', name="segment_range"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("segments.id", ondelete="CASCADE"))
    kind: Mapped[SegmentKind] = mapped_column(enum_column(SegmentKind))
    # Bölümün işlevi: abstract, keywords, references gibi. Tanınmadıysa boştur.
    role: Mapped[str | None] = mapped_column(String(40))
    heading: Mapped[str | None] = mapped_column(String(500))
    # Başlık düzeyi, yalnızca bölümlerde: 1 ana bölüm, 2 alt bölüm
    level: Mapped[int | None]
    start: Mapped[int]
    end: Mapped[int]

    # Bölüm > paragraf > cümle
    children: Mapped[list["Segment"]] = relationship(order_by="Segment.start", passive_deletes=True)


class Reference(Base):
    __tablename__ = "references"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]
    # Kayıttaki veya sıradan çıkarılan numara; yazar–yıl düzeninde boştur.
    number: Mapped[int | None]
    start: Mapped[int] = mapped_column(default=0, server_default="0")
    end: Mapped[int] = mapped_column(default=0, server_default="0")
    raw_text: Mapped[str] = mapped_column(Text)
    # CSL-JSON alanları. Metinde bulunmayan alan eklenmez, tahmin edilmez.
    fields: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    verification_status: Mapped[VerificationStatus] = mapped_column(
        enum_column(VerificationStatus), default=VerificationStatus.UNCHECKED
    )
    # Karşılaştırma sonucu: farklar, eksik bilgiler, kaynak bağlantısı, geri çekilme
    verification: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, server_default="{}")

    # İddia karşılaştırması için OpenAlex'ten alınan özet: status, title, abstract, url
    source_abstract: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, server_default="{}")

    citations: Mapped[list["InTextCitation"]] = relationship(
        secondary=citation_references, back_populates="references", passive_deletes=True
    )


class InTextCitation(Base):
    __tablename__ = "in_text_citations"
    __table_args__ = (CheckConstraint('"start" >= 0 AND "end" >= "start"', name="citation_range"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    raw_text: Mapped[str] = mapped_column(Text)
    # "numeric" veya "author_date"
    citation_format: Mapped[str] = mapped_column(String(20))
    start: Mapped[int]
    end: Mapped[int]

    references: Mapped[list[Reference]] = relationship(
        secondary=citation_references, back_populates="citations", passive_deletes=True
    )
