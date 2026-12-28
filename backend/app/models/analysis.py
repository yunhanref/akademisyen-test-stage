"""Analiz çalıştırmaları ve bütün modüllerin ürettiği ortak bulgu yapısı."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, enum_column, utc_now
from .enums import AnalysisModule, FindingMethod, RunStatus, Severity


class AnalysisRun(Base):
    """Bir modülün tek çalışması. Biri başarısız olsa da diğerleri etkilenmez."""

    __tablename__ = "analysis_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    profile_id: Mapped[int | None] = mapped_column(
        ForeignKey("institution_profiles.id", ondelete="SET NULL")
    )
    module: Mapped[AnalysisModule] = mapped_column(enum_column(AnalysisModule))
    status: Mapped[RunStatus] = mapped_column(enum_column(RunStatus), default=RunStatus.PENDING)
    error: Mapped[str | None] = mapped_column(Text)
    # Uzun süren çalışmalarda ilerleme
    done: Mapped[int] = mapped_column(default=0, server_default="0")
    total: Mapped[int] = mapped_column(default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(default=utc_now)

    findings: Mapped[list["Finding"]] = relationship(cascade="all, delete-orphan")


class Finding(Base):
    __tablename__ = "findings"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("analysis_runs.id", ondelete="CASCADE"), index=True
    )
    # Bulgunun türü, örneğin "citation_missing_in_references"
    code: Mapped[str] = mapped_column(Text)
    severity: Mapped[Severity] = mapped_column(enum_column(Severity))
    method: Mapped[FindingMethod] = mapped_column(enum_column(FindingMethod))
    message: Mapped[str] = mapped_column(Text)
    # Dayanak: kaynak bağlantısı, incelenen kapsam, karşılaştırılan değerler
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    suggestion: Mapped[str | None] = mapped_column(Text)
    # Eksik bölüm gibi bulguların metinde konumu olmayabilir.
    start: Mapped[int | None]
    end: Mapped[int | None]


class AiAnswer(Base):
    """Yapay zekânın yanıtı. Aynı metin ve kural için yeniden istek gönderilmez."""

    __tablename__ = "ai_answers"
    __table_args__ = (UniqueConstraint("document_id", "fingerprint"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    fingerprint: Mapped[str] = mapped_column(String(64))
    model: Mapped[str] = mapped_column(String(100))
    answer: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)


class LiteratureAnswer(Base):
    """Literatür taramasında alınan yapay zekâ yanıtı. Konu cümlesi saklanmaz."""

    __tablename__ = "literature_answers"

    fingerprint: Mapped[str] = mapped_column(String(64), primary_key=True)
    model: Mapped[str] = mapped_column(String(100))
    answer: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
