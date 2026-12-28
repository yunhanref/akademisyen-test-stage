"""Kurumların kendi tanımladığı denetim kuralları."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, enum_column, utc_now
from .enums import Severity


class InstitutionProfile(Base):
    __tablename__ = "institution_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")

    rules: Mapped[list["Rule"]] = relationship(cascade="all, delete-orphan")


class Rule(Base):
    __tablename__ = "rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("institution_profiles.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    rule_type: Mapped[str] = mapped_column(String(40))
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # Kuralın uygulandığı bölüm (Segment.role). Boşsa bütün belge.
    scope: Mapped[str | None] = mapped_column(String(40))
    severity: Mapped[Severity] = mapped_column(enum_column(Severity), default=Severity.MEDIUM)
    # Kılavuzdaki dayanak madde
    source_clause: Mapped[str | None] = mapped_column(Text)
    # Kural, yetkili onaylayana kadar etkin değildir.
    is_active: Mapped[bool] = mapped_column(default=False)


class Guide(Base):
    """Kurumun yazım kılavuzu ve ondan çıkarılan kural taslakları.

    Taslak kural değildir: yetkili ekleyene kadar `rules` tablosuna yazılmaz.
    """

    __tablename__ = "guides"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("institution_profiles.id", ondelete="CASCADE"), unique=True
    )
    filename: Mapped[str] = mapped_column(String(255))
    text: Mapped[str] = mapped_column(Text)
    # PDF sayfalarının metindeki başlangıcı: [[konum, sayfa], ...]
    pages: Mapped[list[list[int]]] = mapped_column(JSON, default=list)
    # Bekleyen taslaklar. Kural çıkarma henüz yapılmadıysa boştur (None).
    drafts: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    # Yapay zekânın önerdiği ama kurala çevrilemeyen madde sayısı
    skipped: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
