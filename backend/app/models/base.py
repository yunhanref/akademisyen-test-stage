from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import Enum
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


def utc_now() -> datetime:
    return datetime.now(UTC)


def enum_column(enum_type: type[StrEnum]) -> Enum:
    """Enum'u adıyla değil değeriyle, okunabilir metin olarak saklar."""
    return Enum(
        enum_type,
        native_enum=False,
        length=40,
        values_callable=lambda members: [member.value for member in members],
    )
