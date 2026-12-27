"""Kurumların kendi tanımladığı denetim kuralları."""

from typing import Any

from sqlalchemy import JSON, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, enum_column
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
