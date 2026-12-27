"""Word belgesinden metin ve başlık çıkarma.

python-docx'in `paragraph.text` özelliği içerik denetimlerindeki (w:sdt) metni atlar. Mendeley ve
Zotero gibi programlar atıfları ve kaynakçayı burada tuttuğu için XML doğrudan gezilir.
"""

import io
import re
import zipfile
from collections.abc import Iterator
from typing import Any

import docx
from docx.oxml.ns import qn

from .blocks import Block, ParsedFile, UnreadableDocument
from .headings import find_role, number_level

MAX_UNCOMPRESSED = 300 * 1024 * 1024
MAX_HEADING_WORDS = 15
_SKIPPED_PARENTS = {qn("w:txbxContent"), qn("w:tbl")}


def read_docx(data: bytes) -> ParsedFile:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            # Küçük görünüp açılınca belleği dolduran dosyaları reddet.
            if sum(info.file_size for info in archive.infolist()) > MAX_UNCOMPRESSED:
                raise UnreadableDocument("Belgenin içeriği işlenemeyecek kadar büyük.")
        document = docx.Document(io.BytesIO(data))
    except UnreadableDocument:
        raise
    except Exception as error:
        raise UnreadableDocument("Word belgesi açılamadı. Dosya bozuk olabilir.") from error

    styles = StyleTable(document)
    title = None
    blocks: list[Block] = []
    for element, text in iter_blocks(document):
        if element.tag == qn("w:tr"):
            blocks.append(Block(text))
            continue
        style = styles.name(element)
        if style == "title" and title is None:
            title = text
        in_toc = style.startswith("toc") or style.startswith("içindekiler")
        level = None if in_toc or style == "title" else _heading_level(element, text, styles)
        blocks.append(Block(text, heading_level=level, in_toc=in_toc))

    if not blocks:
        raise UnreadableDocument("Belgede okunabilir metin bulunamadı.")
    return ParsedFile(blocks, title=title, warnings=_warnings(document))


def iter_blocks(document) -> Iterator[tuple[Any, str]]:
    """Metne giren paragrafları ve tablo satırlarını belgedeki sırayla verir."""
    for element in document.element.body.iter(qn("w:p"), qn("w:tr")):
        if element.tag == qn("w:tr"):
            if any(parent.tag == qn("w:txbxContent") for parent in element.iterancestors()):
                continue
            cells = [_text(cell) for cell in element.findall(qn("w:tc"))]
            if any(cells):
                yield element, " | ".join(cells)
        elif not any(parent.tag in _SKIPPED_PARENTS for parent in element.iterancestors()):
            if text := _text(element):
                yield element, text


def _text(element) -> str:
    """Eklenen metni alır; silinen metni, alan kodlarını ve metin kutularını almaz."""
    parts = []
    for node in element.iter(qn("w:t"), qn("w:tab"), qn("w:br"), qn("w:noBreakHyphen")):
        box = next((p for p in node.iterancestors() if p.tag == qn("w:txbxContent")), None)
        if box is not None:
            continue
        if node.tag == qn("w:t"):
            parts.append(node.text or "")
        elif node.tag == qn("w:noBreakHyphen"):
            parts.append("-")
        elif node.getparent().tag == qn("w:r"):
            parts.append(" ")
    return re.sub(r"\s+", " ", "".join(parts)).strip()


class StyleTable:
    """Stil adı, ana hat düzeyi ve kalınlık bilgisini stil zincirinden çözer."""

    def __init__(self, document) -> None:
        self._by_id = {}
        self._default = None
        for style in document.styles.element.findall(qn("w:style")):
            self._by_id[style.get(qn("w:styleId"))] = style
            if style.get(qn("w:type")) == "paragraph" and style.get(qn("w:default")) in (
                "1",
                "true",
            ):
                self._default = style

    def chain(self, paragraph):
        properties = paragraph.find(qn("w:pPr"))
        reference = None if properties is None else properties.find(qn("w:pStyle"))
        if reference is None:
            return self._ancestry(self._default)
        return self.based_on(reference)

    def based_on(self, reference):
        """Stili ve dayandığı stilleri yakından uzağa verir."""
        return self._ancestry(self._by_id.get(reference.get(qn("w:val"))))

    def _ancestry(self, style):
        seen = set()
        while style is not None and id(style) not in seen:
            seen.add(id(style))
            yield style
            base = style.find(qn("w:basedOn"))
            style = None if base is None else self._by_id.get(base.get(qn("w:val")))

    def name(self, paragraph) -> str:
        style = next(self.chain(paragraph), None)
        name = None if style is None else style.find(qn("w:name"))
        return "" if name is None else name.get(qn("w:val"), "").lower()

    def outline_level(self, paragraph) -> int | None:
        for holder in (paragraph, *self.chain(paragraph)):
            properties = holder.find(qn("w:pPr"))
            outline = None if properties is None else properties.find(qn("w:outlineLvl"))
            if outline is not None:
                value = int(outline.get(qn("w:val"), "9"))
                return value + 1 if value < 9 else None  # 9: gövde metni
        for style in self.chain(paragraph):
            name = style.find(qn("w:name"))
            match = re.match(r"(?:heading|başlık) (\d)", (name.get(qn("w:val")) or "").lower())
            if match:
                return int(match.group(1))
        return None

    def bold(self, paragraph) -> bool:
        return any(_bold(style.find(qn("w:rPr"))) for style in self.chain(paragraph))


def _bold(properties) -> bool | None:
    mark = None if properties is None else properties.find(qn("w:b"))
    return None if mark is None else mark.get(qn("w:val"), "1") not in ("0", "false", "off")


def _heading_level(paragraph, text: str, styles: StyleTable) -> int | None:
    level = styles.outline_level(paragraph)
    if level is not None:
        return level

    # Birçok tezde başlıklar stil yerine elle kalın yazılıyor.
    if len(text.split()) > MAX_HEADING_WORDS or text.endswith((".", ",", ";", ":")):
        return None
    runs = [
        r
        for r in paragraph.iter(qn("w:r"))
        if "".join(t.text or "" for t in r.iter(qn("w:t"))).strip()
    ]
    inherited = styles.bold(paragraph)
    all_bold = all(
        inherited if (own := _bold(run.find(qn("w:rPr")))) is None else own for run in runs
    )
    numbered = number_level(text)
    if find_role(text) or (all_bold and numbered):
        return numbered or 1
    return None


def _warnings(document) -> list[str]:
    warnings = []
    for kind, label in (("footnotes", "Dipnotlar"), ("endnotes", "Son notlar")):
        for relation in document.part.rels.values():
            if relation.reltype.endswith(f"/{kind}"):
                # Boş belgede de ayraç notları bulunur; gerçek notların kimliği 1'den başlar.
                if re.search(rb'<w:(?:foot|end)note\b[^>]*w:id="[1-9]', relation.target_part.blob):
                    warnings.append(f"{label} metne dahil edilmedi. Buradaki atıflar denetlenmez.")
    body = document.element.body
    if next(body.iter(qn("w:txbxContent")), None) is not None:
        warnings.append("Metin kutularındaki yazılar dahil edilmedi.")
    if next(body.iter(qn("w:ins"), qn("w:del")), None) is not None:
        warnings.append(
            "Belgede izlenen değişiklikler var. Eklenen metin alındı, silinen metin alınmadı."
        )
    return warnings
