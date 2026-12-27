"""Dış veri kaynakları. Yalnızca künye bilgisi gönderilir, belge metni gönderilmez."""

from .client import SourceClient, SourceUnavailable
from .records import SourceRecord

__all__ = ["SourceClient", "SourceRecord", "SourceUnavailable"]
