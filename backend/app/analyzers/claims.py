"""Bilgi doğrulama: atıflı cümleyi kaynağının özetiyle eşleştirir, yapay zekâ yanıtını denetler.

Eşleştirme yapay zekâ kullanmaz. Özette bulunmayan alıntıya dayanan sonuç gösterilmez.
"""

import re
from bisect import bisect_right
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from ..ai.claims import VERSION, ComparedPair, UncitedAnswer
from ..ai.rule_check import fingerprint
from ..documents.headings import SectionRole
from ..literature.publications import from_work
from ..models import InTextCitation, Reference, Segment, SegmentKind
from ..sources import SourceClient, SourceUnavailable
from ..sources.records import from_openalex
from .rules import RuleContext, find_quotes
from .verification import is_same_work

# Tek istekte gönderilen eşleşme ve karakter sayısı
PAIRS_PER_REQUEST = 5
CHARACTERS_PER_REQUEST = 12_000
_PARALLEL = 4
# Atıf ayrı bir cümle gibi duruyorsa iddia önceki cümlededir.
_MIN_WORDS = 3

# Kaynak gösterilmesi beklenmeyen bölümler; teşekkür ve kapakta kişi adları bulunur.
_NOT_SEARCHED = {
    SectionRole.FRONT_MATTER,
    SectionRole.ABSTRACT,
    SectionRole.ABSTRACT_EN,
    SectionRole.KEYWORDS,
    SectionRole.KEYWORDS_EN,
    SectionRole.TOC,
    SectionRole.ACKNOWLEDGEMENTS,
    SectionRole.REFERENCES,
    SectionRole.APPENDIX,
}


# --- Kaynağın özeti -------------------------------------------------------------------------


def needs_abstract(reference: Reference) -> bool:
    return reference.source_abstract.get("status") in (None, "unreachable")


def fetch_abstracts(
    items: list[tuple[int, dict[str, Any]]], make_client: Callable[[], SourceClient]
) -> dict[int, dict[str, str]]:
    """Kaynakça kayıtlarının özetleri. OpenAlex'e yalnızca DOI veya başlık gider."""

    def run(share: list[tuple[int, dict[str, Any]]]) -> list[tuple[int, dict[str, str]]]:
        # İstemci iş parçacıkları arasında paylaşılamaz.
        with make_client() as client:
            return [(key, find_abstract(fields, client)) for key, fields in share]

    shares = [share for i in range(_PARALLEL) if (share := items[i::_PARALLEL])]
    if not shares:
        return {}
    with ThreadPoolExecutor(len(shares)) as pool:
        return dict(found for share in pool.map(run, shares) for found in share)


def find_abstract(fields: dict[str, Any], client: SourceClient) -> dict[str, str]:
    """Başka bir yayının özetiyle karşılaştırmamak için başlık da eşleşmelidir."""
    title, doi = fields.get("title"), fields.get("DOI")
    result = {"status": "missing", "title": "", "abstract": "", "url": ""}

    def candidates() -> Iterator[dict[str, Any]]:
        if doi and (work := client.work_by_doi(doi)):
            if not title or is_same_work(fields, from_openalex(work)):
                yield work
        if title:
            yield from (
                work
                for work in client.works_by_title(title)
                if is_same_work(fields, from_openalex(work))
            )

    try:
        for work in candidates():
            item = from_work(work)
            if item is None:
                continue
            if item.abstract:
                return {
                    "status": "found",
                    "title": item.title,
                    "abstract": item.abstract,
                    "url": item.url,
                }
            if not result["title"]:
                result.update(title=item.title, url=item.url)
    except SourceUnavailable:
        # Özetin olmadığı bilinmiyor; sonraki denetimde yeniden sorulur.
        return {**result, "status": "unreachable"}
    return result


# --- Atıflı cümleler ------------------------------------------------------------------------


@dataclass
class Pair:
    """Atıflı cümle ve kaynaklarından biri"""

    start: int
    end: int
    sentence: str
    reference: Reference

    @property
    def abstract(self) -> str:
        return self.reference.source_abstract.get("abstract", "")

    @property
    def mark(self) -> str:
        source = f"{self.reference.source_abstract.get('title')}\n{self.abstract}"
        return fingerprint(self.sentence, source, VERSION)


def find_pairs(context: RuleContext, citations: list[InTextCitation]) -> list[Pair]:
    sentences = _sentences(context)
    pairs: dict[tuple[int, int], Pair] = {}
    for citation in citations:
        if not citation.references:
            continue
        start, end = _claim_range(context.text, sentences, citation, citations)
        for reference in citation.references:
            pairs.setdefault(
                (start, reference.id), Pair(start, end, context.text[start:end], reference)
            )
    return sorted(pairs.values(), key=lambda pair: (pair.start, pair.reference.position))


def _sentences(context: RuleContext) -> list[Segment]:
    return [s for s in context.segments if s.kind == SegmentKind.SENTENCE]


def _claim_range(
    text: str, sentences: list[Segment], citation: InTextCitation, citations: list[InTextCitation]
) -> tuple[int, int]:
    index = bisect_right(sentences, citation.start, key=lambda s: s.start) - 1
    if index < 0 or sentences[index].end <= citation.start:
        return citation.start, citation.end
    sentence = sentences[index]
    start, end = sentence.start, max(sentence.end, citation.end)
    previous = sentences[index - 1] if index else None
    if (
        previous
        and previous.parent_id == sentence.parent_id
        and _words_without_citations(text, start, end, citations) < _MIN_WORDS
    ):
        start = previous.start
    return start, end


def _words_without_citations(
    text: str, start: int, end: int, citations: list[InTextCitation]
) -> int:
    rest, position = [], start
    for item in sorted(citations, key=lambda c: c.start):
        if item.end <= start or item.start >= end:
            continue
        rest.append(text[position : max(position, item.start)])
        position = max(position, item.end)
    rest.append(text[position:end])
    return len(re.findall(r"[^\W\d_]{2,}", " ".join(rest)))


def compare_text(pairs: list[Pair]) -> str:
    """Onay penceresinde gösterilen ve gönderilen metin aynıdır."""
    return "\n\n".join(
        f'<eslesme no="{number}">\n<cumle>\n{pair.sentence}\n</cumle>\n'
        f"<ozet>\n{pair.abstract}\n</ozet>\n</eslesme>"
        for number, pair in enumerate(pairs, 1)
    )


NO_QUOTE = "Yapay zekânın gösterdiği dayanak özette bulunamadığı için sonuç verilmedi."


def check_pair(pair: Pair, answer: dict[str, Any]) -> tuple[str, str, str]:
    """Sonuç, gerekçe ve özetteki dayanak"""
    item = ComparedPair(**answer)
    if item.verdict == "not_assessable":
        return item.verdict, item.reason, ""
    abstract = pair.abstract
    places = find_quotes(abstract, [(0, len(abstract))], [item.quote])
    if not places:
        return "not_assessable", NO_QUOTE, ""
    return item.verdict, item.reason, abstract[slice(*places[0])]


# --- Atıfsız iddialar -----------------------------------------------------------------------


@dataclass
class Chunk:
    """Tek istekte incelenen ardışık bölümler"""

    labels: list[str] = field(default_factory=list)
    blocks: list[str] = field(default_factory=list)
    ranges: list[tuple[int, int]] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n\n".join(self.blocks)

    @property
    def mark(self) -> str:
        return fingerprint("atıfsız", self.text, VERSION)


def find_chunks(context: RuleContext) -> list[Chunk]:
    chunks: list[Chunk] = []
    size = CHARACTERS_PER_REQUEST
    for section in _searched_sections(context):
        heading = (section.heading or "").strip()
        named: Chunk | None = None
        for paragraph in section.children:
            text = context.text[paragraph.start : paragraph.end]
            if not chunks or size + len(text) > CHARACTERS_PER_REQUEST:
                chunks.append(Chunk())
                size = 0
            chunk = chunks[-1]
            if chunk is not named:
                chunk.labels.append(heading)
                chunk.blocks.append(f"## {heading}")
                named = chunk
            chunk.blocks.append(text)
            chunk.ranges.append((paragraph.start, paragraph.end))
            size += len(text)
    return chunks


def _searched_sections(context: RuleContext) -> Iterator[Segment]:
    skipped: int | None = None
    for section in context.sections:
        level = section.level or 1
        # Atlanan bölümün alt bölümleri de atlanır.
        if skipped is not None and level > skipped:
            continue
        skipped = level if section.role in _NOT_SEARCHED else None
        if skipped is None and section.heading and section.heading.strip() != context.title.strip():
            yield section


def uncited_claims(
    context: RuleContext, chunk: Chunk, pairs: list[Pair], answer: dict[str, Any]
) -> list[tuple[int, int, str]]:
    """Metinde bulunan ve gerçekten atıf taşımayan cümleler"""
    found: dict[int, tuple[int, int, str]] = {}
    sentences = _sentences(context)
    cited = [(c.start, c.end) for c in context.citations] + [(p.start, p.end) for p in pairs]
    for item in UncitedAnswer(**answer).items:
        places = find_quotes(context.text, chunk.ranges, [item.quote])
        if not places or len(item.quote.split()) < _MIN_WORDS:
            continue
        start, end = places[0]
        touched = [s for s in sentences if s.start < end and s.end > start]
        if touched:
            start, end = touched[0].start, touched[-1].end
        if any(first < end and last > start for first, last in cited):
            continue
        found.setdefault(start, (start, end, item.reason))
    return sorted(found.values())
