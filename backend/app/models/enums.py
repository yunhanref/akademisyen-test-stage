"""Modeldeki sabit değerler. Türkçe karşılıkları arayüzde tutulur."""

from enum import StrEnum


class SegmentKind(StrEnum):
    SECTION = "section"
    PARAGRAPH = "paragraph"
    SENTENCE = "sentence"


class VerificationStatus(StrEnum):
    """Künye doğrulama sonucu.

    NOT_FOUND kaynağın sahte olduğu anlamına gelmez. Ağ hatası her zaman UNCHECKED olur.
    """

    VERIFIED = "verified"
    MISMATCH = "mismatch"
    NOT_FOUND = "not_found"
    UNCHECKED = "unchecked"


class AnalysisModule(StrEnum):
    HEADINGS = "headings"
    CITATIONS = "citations"
    REFERENCES = "references"
    RULES = "rules"
    CLAIMS = "claims"
    AI_USAGE = "ai_usage"


class RunStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class Severity(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class FindingMethod(StrEnum):
    """Bulgunun nasıl üretildiği. Kullanıcıya her bulguda gösterilir."""

    DETERMINISTIC = "deterministic"
    DATA_SOURCE = "data_source"
    AI_INTERPRETATION = "ai_interpretation"


class TextView(StrEnum):
    """Metnin ekranda gösterildiği stil. Kayıtlı metin hep özgündür."""

    ORIGINAL = "original"
    APA = "apa"
    IEEE = "ieee"
