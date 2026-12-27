"""Word belgesindeki yazı tipi, punto, satır aralığı, hizalama ve kenar boşluğunu ölçer.

Değer önce paragrafın veya yazının kendisinde, sonra stil zincirinde, en son belgenin varsayılan
ayarlarında aranır. Bir paragrafta en çok karakterin kullandığı yazı tipi ve punto alınır.
"""

import io
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import docx
from docx.oxml import parse_xml
from docx.oxml.ns import qn

from .docx_reader import StyleTable, iter_blocks

_TWIPS_PER_CM = 567
_ALIGNMENTS = {
    "both": "justify",
    "distribute": "justify",
    "center": "center",
    "right": "right",
    "end": "right",
}
_DRAWING = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


@dataclass
class ParagraphFormat:
    start: int
    # Belgenin kaçıncı sayfa düzeni kesiminde olduğu
    page_section: int
    style: str
    in_table: bool
    font: str
    size: float
    bold: bool
    caps: bool
    alignment: str
    # Tam veya en az değer verilmişse (ör. 18 nk) kat olarak bilinemez.
    line_spacing: float | None
    # Numarayı Word veriyorsa metinde görünmez.
    numbered: bool


@dataclass
class Formatting:
    paragraphs: dict[int, ParagraphFormat] = field(default_factory=dict)
    # Her kesimin kenar boşlukları, santimetre
    margins: list[dict[str, float]] = field(default_factory=list)


def measure(data: bytes, text: str) -> Formatting | None:
    """Okunan metin `text` ile aynı değilse konumlar kayar; `None` döner."""
    document = docx.Document(io.BytesIO(data))
    styles = StyleTable(document)
    resolver = _Resolver(document, styles)
    result = Formatting()
    start, lines = 0, []
    body = document.element.body
    section_of = _page_sections(body, result.margins)
    for element, line in iter_blocks(document):
        lines.append(line)
        top = element
        while top.getparent() is not body:
            top = top.getparent()
        result.paragraphs[start] = resolver.paragraph(
            next(element.iter(qn("w:p")), element),
            start,
            section_of[top],
            in_table=element.tag == qn("w:tr"),
        )
        start += len(line) + 1
    return result if "\n".join(lines) == text else None


def _page_sections(body, margins: list[dict[str, float]]) -> dict[Any, int]:
    """Gövdedeki her öğenin kesim numarasını döndürür, kenar boşluklarını `margins`e yazar."""
    numbers = {}
    for child in body:
        numbers[child] = len(margins)
        end = (
            child if child.tag == qn("w:sectPr") else child.find(f"{qn('w:pPr')}/{qn('w:sectPr')}")
        )
        if end is not None:
            margin = end.find(qn("w:pgMar"))
            values = {} if margin is None else margin.attrib

            def cm(name: str, values=values) -> float:
                return float(values.get(qn(f"w:{name}"), 0)) / _TWIPS_PER_CM

            margins.append(
                {
                    "left": cm("left") + cm("gutter"),
                    "right": cm("right"),
                    "top": abs(cm("top")),
                    "bottom": abs(cm("bottom")),
                }
            )
    return numbers


class _Resolver:
    def __init__(self, document, styles: StyleTable) -> None:
        self._styles = styles
        root = document.styles.element
        self._run_defaults = root.find(f"{qn('w:docDefaults')}/{qn('w:rPrDefault')}/{qn('w:rPr')}")
        self._paragraph_defaults = root.find(
            f"{qn('w:docDefaults')}/{qn('w:pPrDefault')}/{qn('w:pPr')}"
        )
        self._theme = _theme_fonts(document)

    def paragraph(self, element, start: int, page_section: int, in_table: bool) -> ParagraphFormat:
        chain = [s.find(qn("w:rPr")) for s in self._styles.chain(element)]
        fonts, sizes, bolds, caps = Counter(), Counter(), Counter(), Counter()
        for run in element.iter(qn("w:r")):
            length = sum(len((t.text or "").strip()) for t in run.iter(qn("w:t")))
            if not length:
                continue
            own = run.find(qn("w:rPr"))
            reference = None if own is None else own.find(qn("w:rStyle"))
            character = (
                []
                if reference is None
                else [s.find(qn("w:rPr")) for s in self._styles.based_on(reference)]
            )
            holders = [own, *character, *chain, self._run_defaults]
            fonts[_first(holders, self._font) or "Times New Roman"] += length
            sizes[_first(holders, _size) or 10.0] += length
            bolds[bool(_first(holders, lambda h: _flag(h, "w:b")))] += length
            caps[bool(_first(holders, lambda h: _flag(h, "w:caps")))] += length

        properties = [
            element.find(qn("w:pPr")),
            *(s.find(qn("w:pPr")) for s in self._styles.chain(element)),
            self._paragraph_defaults,
        ]
        spacing = _first(properties, _line)
        return ParagraphFormat(
            start=start,
            page_section=page_section,
            style=self._styles.name(element),
            in_table=in_table,
            font=_most(fonts, "Times New Roman"),
            size=_most(sizes, 10.0),
            bold=_most(bolds, False),
            caps=_most(caps, False),
            alignment=_ALIGNMENTS.get(_first(properties, _alignment) or "", "left"),
            line_spacing=1.0 if spacing is None else spacing[0],
            numbered=bool(_first(properties, _numbering)),
        )

    def _font(self, holder) -> str | None:
        fonts = holder.find(qn("w:rFonts"))
        if fonts is None:
            return None
        # Tema yazı tipi, aynı öğedeki adın önüne geçer.
        for name in ("ascii", "hAnsi"):
            if theme := fonts.get(qn(f"w:{name}Theme")):
                return self._theme.get("major" if theme.startswith("major") else "minor")
            if value := fonts.get(qn(f"w:{name}")):
                return value
        return None


def _first(holders, getter: Callable):
    for holder in holders:
        if holder is not None and (value := getter(holder)) is not None:
            return value
    return None


def _most(counter: Counter, fallback):
    return counter.most_common(1)[0][0] if counter else fallback


def _size(holder) -> float | None:
    size = holder.find(qn("w:sz"))
    return None if size is None else float(size.get(qn("w:val"))) / 2


def _flag(holder, tag: str) -> bool | None:
    mark = holder.find(qn(tag))
    return None if mark is None else mark.get(qn("w:val"), "1") not in ("0", "false", "off")


def _line(holder) -> tuple[float | None] | None:
    spacing = holder.find(qn("w:spacing"))
    value = None if spacing is None else spacing.get(qn("w:line"))
    if value is None:
        return None
    # Tam değer de bulunmuş sayılsın diye demet döner; stil zincirinde aramaya devam edilmez.
    return (float(value) / 240 if spacing.get(qn("w:lineRule"), "auto") == "auto" else None,)


def _alignment(holder) -> str | None:
    alignment = holder.find(qn("w:jc"))
    return None if alignment is None else alignment.get(qn("w:val"))


def _numbering(holder) -> bool | None:
    number = holder.find(f"{qn('w:numPr')}/{qn('w:numId')}")
    return None if number is None else number.get(qn("w:val")) != "0"


def _theme_fonts(document) -> dict[str, str]:
    for relation in document.part.rels.values():
        if relation.reltype.endswith("/theme") and not relation.is_external:
            root = parse_xml(relation.target_part.blob)
            return {
                kind: latin.get("typeface")
                for kind in ("major", "minor")
                if (latin := root.find(f".//{_DRAWING}{kind}Font/{_DRAWING}latin")) is not None
            }
    return {}
