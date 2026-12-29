"""YZ kullanım analizi. Ölçüm bu bilgisayarda yapılır, dışarı hiçbir şey gönderilmez."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from ..analyzers.ai_usage import (
    MAX_PHRASES,
    MAX_VARIETY,
    MIN_VARIATION,
    MIN_WORDS,
    SectionUsage,
    measure_usage,
)
from ..analyzers.rules import RuleContext
from ..analyzers.service import rule_context
from ..models import Document
from .documents import DbSession, TextRange, get_document

router = APIRouter(prefix="/documents/{document_id}", tags=["YZ kullanım analizi"])


class SignView(BaseModel):
    key: Literal["variation", "variety", "phrases"]
    # Sınırı aşıyor
    flagged: bool
    value: float
    limit: float


class PhraseView(BaseModel):
    phrase: str
    places: list[TextRange]


class SectionUsageView(BaseModel):
    start: int
    heading: str
    words: int
    # Bölüm kısaysa boştur, düzey üretilmez.
    level: Literal["low", "medium", "high"] | None
    signs: list[SignView]
    usual_length: tuple[int, int]
    phrases: list[PhraseView]


class UsageView(BaseModel):
    # Sınırlar Türkçe metinlerle belirlendi; başka dilde ölçüm yapılmaz.
    supported: bool
    min_words: int
    sections: list[SectionUsageView]


@router.get("/ai-usage")
def read_usage(document_id: int, session: DbSession) -> UsageView:
    document = get_document(session, document_id)
    return usage_view(document, rule_context(session, document))


def usage_view(document: Document, context: RuleContext) -> UsageView:
    supported = document.language in (None, "tr")
    found = measure_usage(context) if supported else []
    return UsageView(
        supported=supported, min_words=MIN_WORDS, sections=[_view(item) for item in found]
    )


def _view(item: SectionUsage) -> SectionUsageView:
    limits = {"variation": MIN_VARIATION, "variety": MAX_VARIETY, "phrases": MAX_PHRASES}
    phrases = sorted(item.places.items(), key=lambda pair: -len(pair[1]))
    return SectionUsageView(
        start=item.start,
        heading=item.heading,
        words=item.words,
        level=item.level,
        signs=[
            SignView(
                key=key,
                flagged=flagged,
                value=round(getattr(item.measures, key), 2),
                limit=limits[key],
            )
            for key, flagged in item.signs.items()
        ],
        usual_length=item.usual_length,
        phrases=[
            PhraseView(phrase=phrase, places=[TextRange(start=a, end=b) for a, b in places])
            for phrase, places in phrases
        ],
    )
