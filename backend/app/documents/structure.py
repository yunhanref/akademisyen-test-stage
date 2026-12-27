"""Blokları tek bir metne ve konumları belli bölüm, paragraf, cümle kayıtlarına dönüştürür."""

import re
from collections.abc import Collection
from dataclasses import dataclass

from ..models import Segment, SegmentKind
from .blocks import Block
from .headings import SectionRole, find_role, number_level, split_run_in

MAX_HEADING = 500

_TR = set("ve bir bu ile için olarak da de olan gibi daha çok ancak göre".split())
_EN = set("the of and in to is that for with as are this by on from".split())

_ABBREVIATIONS = {
    "vd", "ark", "vb", "vs", "bkz", "örn", "dr", "prof", "doç", "öğr", "gör", "yrd", "sn", "no",
    "s", "ss", "sy", "c", "çev", "ed", "haz", "yay", "şek", "tab", "al", "e.g", "i.e", "fig",
    "figs", "eq", "cf", "pp", "p", "vol", "mr", "mrs", "ms", "st", "approx", "dept",
}  # fmt: skip
_SENTENCE_END = re.compile(r"[.!?…]+[\"”’')\]]*\s+(?=[\"“‘'(\[]?[A-ZÇĞİÖŞÜÂÎÛ0-9])")


def detect_language(text: str) -> str | None:
    words = re.findall(r"[^\W\d_]+", text.lower())
    turkish = sum(word in _TR for word in words)
    english = sum(word in _EN for word in words)
    if turkish + english < 5:
        return None
    return "tr" if turkish >= english else "en"


def sentence_ranges(text: str) -> list[tuple[int, int]]:
    ranges, start = [], 0
    for match in _SENTENCE_END.finditer(text):
        before = text[start : match.start()].rsplit(None, 1)
        last = before[-1].lstrip("(\"“'[").lower() if before else ""
        ends_with_dot = match.group().startswith(".") and not match.group().startswith("..")
        # "vd.", "A." ve "3." cümle bitirmez. "2020." gibi yıllar bitirir.
        if ends_with_dot and (last in _ABBREVIATIONS or re.fullmatch(r"[^\W\d]|\d{1,2}", last)):
            continue
        end = start + len(text[start : match.end()].rstrip())
        ranges.append((start, end))
        start = match.end()
    if start < len(text):
        ranges.append((start, len(text)))
    return ranges


@dataclass
class SectionMark:
    """Bölümün başladığı satır. Bölüm bir sonraki işarete kadar sürer."""

    start: int
    heading: str | None = None
    role: str | None = None
    level: int = 1


def build(blocks: list[Block]) -> tuple[str, list[SectionMark]]:
    """Blokları satırlara yazar ve bölüm başlangıçlarını bulur."""
    text = "\n".join(block.text for block in blocks)
    marks: list[SectionMark] = []
    start = 0
    for block in blocks:
        run_in = None if block.heading_level or block.in_toc else split_run_in(block.text)
        if block.heading_level:
            heading = block.text[:MAX_HEADING]
            marks.append(SectionMark(start, heading, find_role(block.text), block.heading_level))
        elif run_in:
            marks.append(SectionMark(start, run_in[0], find_role(run_in[0])))
        elif block.in_toc and (not marks or marks[-1].role != SectionRole.TOC):
            marks.append(SectionMark(start, role=SectionRole.TOC))
        elif not marks:
            marks.append(SectionMark(start, role=SectionRole.FRONT_MATTER))
        start += len(block.text) + 1

    if detect_language(text) == "en":
        _use_abstract_as_main(marks)
    return text, marks


def _use_abstract_as_main(marks: list[SectionMark]) -> None:
    """İngilizce belgede "Abstract" asıl özettir; Türkçe belgede ikinci dildeki özettir."""
    roles = {mark.role for mark in marks}
    for english, main in (
        (SectionRole.ABSTRACT_EN, SectionRole.ABSTRACT),
        (SectionRole.KEYWORDS_EN, SectionRole.KEYWORDS),
    ):
        if main not in roles:
            for mark in marks:
                if mark.role == english:
                    mark.role = main


def make_segments(
    text: str, marks: list[SectionMark], ignored: Collection[int] = ()
) -> list[Segment]:
    """İşaretlerden bölüm, paragraf ve cümle kayıtlarını üretir. Liste hepsini içerir.

    `ignored` konumunda başlayan satırlar metinde kalır ama hiçbir kayda girmez.
    """
    result: list[Segment] = []
    for index, mark in enumerate(marks):
        end = marks[index + 1].start - 1 if index + 1 < len(marks) else len(text)
        section = Segment(
            kind=SegmentKind.SECTION,
            heading=mark.heading,
            role=mark.role,
            level=mark.level,
            start=mark.start,
            end=end,
        )
        result.append(section)
        for start, stop in _paragraph_ranges(text, mark, end):
            if start in ignored:
                continue
            paragraph = Segment(kind=SegmentKind.PARAGRAPH, start=start, end=stop)
            section.children.append(paragraph)
            result.append(paragraph)
            if mark.role in (SectionRole.REFERENCES, SectionRole.TOC):
                continue
            for a, b in sentence_ranges(text[start:stop]):
                sentence = Segment(kind=SegmentKind.SENTENCE, start=start + a, end=start + b)
                paragraph.children.append(sentence)
                result.append(sentence)
    return result


def _paragraph_ranges(text: str, mark: SectionMark, end: int) -> list[tuple[int, int]]:
    ranges, start = [], mark.start
    while start <= end and start < len(text):
        stop = text.find("\n", start, end)
        stop = end if stop == -1 else stop
        content = start
        if start == mark.start and mark.heading is not None:
            line = text[start:stop]
            run_in = None if line[:MAX_HEADING] == mark.heading else split_run_in(line)
            content = start + run_in[1] if run_in else stop
        if content < stop:
            ranges.append((content, stop))
        start = stop + 1
    return ranges


# --- Kullanıcı düzeltmeleri ------------------------------------------------------------


def line_range(text: str, start: int) -> tuple[int, int] | None:
    """`start` bir satırın başıysa satırın aralığını döndürür."""
    if not 0 <= start < len(text) or (start and text[start - 1] != "\n"):
        return None
    end = text.find("\n", start)
    return start, len(text) if end == -1 else end


def add_mark(
    text: str, marks: list[SectionMark], start: int, role: str | None, level: int | None = None
) -> None:
    """`start` konumundaki satırı başlık yapar."""
    found = line_range(text, start)
    if found is None:
        raise ValueError("Yalnızca satırın tamamı bölüm başlığı yapılabilir.")
    line = text[slice(*found)]
    if len(line) > MAX_HEADING:
        raise ValueError("Bu satır bölüm başlığı olamayacak kadar uzun.")
    if any(mark.start == start and mark.heading is not None for mark in marks):
        raise ValueError("Bu satır zaten bir bölüm başlığı.")
    # Aynı satırda başlayan başlıksız bölümün yerini alır.
    marks[:] = [mark for mark in marks if mark.start != start]
    marks.append(
        SectionMark(start, line, role or find_role(line), level or number_level(line) or 1)
    )
    marks.sort(key=lambda mark: mark.start)


def remove_mark(marks: list[SectionMark], mark: SectionMark) -> None:
    """Başlığı düz metne çevirir; içeriği önceki bölüme katılır."""
    if mark is marks[0]:
        mark.heading, mark.role, mark.level = None, SectionRole.FRONT_MATTER, 1
    else:
        marks.remove(mark)


def word_count(text: str) -> int:
    """Harf veya rakam içeren parçaları sayar. "Türkiye'nin" ve "2020-2021" tek kelimedir."""
    return sum(any(c.isalnum() for c in token) for token in text.split())
