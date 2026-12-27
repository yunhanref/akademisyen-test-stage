"""Metin tabanlı PDF'ten paragraf ve başlık çıkarma.

PDF paragraf veya başlık bilgisi taşımaz; yalnızca kelimelerin sayfadaki yeri bilinir. Buradaki
sonuç bu yüzden bir tahmindir ve kullanıcı arayüzde düzeltebilir.
"""

import io
import re
from collections import Counter
from dataclasses import dataclass
from statistics import median

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect

from .blocks import Block, ParsedFile, UnreadableDocument
from .headings import SectionRole, find_role, number_level, split_run_in

MAX_PAGES = 500
MIN_CHARS_PER_PAGE = 40
MAX_HEADING_WORDS = 15


@dataclass
class Line:
    text: str
    x0: float
    x1: float
    top: float
    bottom: float
    size: float
    bold: bool
    page: int
    # Satırın bulunduğu sütunun kenarları
    left: float = 0
    right: float = 0
    # Sayfa ve sütun değişiminde artar
    flow: int = 0


def read_pdf(data: bytes) -> ParsedFile:
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            if len(pdf.pages) > MAX_PAGES:
                raise UnreadableDocument(f"PDF en fazla {MAX_PAGES} sayfa olabilir.")
            pages, empty = [], []
            for number, page in enumerate(pdf.pages, start=1):
                lines = _page_lines(page, number)
                if sum(len(line.text) for line in lines) < MIN_CHARS_PER_PAGE:
                    empty.append(number)
                pages.append((lines, page.height))
                page.close()  # Uzun belgelerde bellek kullanımını sınırlar.
    except UnreadableDocument:
        raise
    except Exception as error:
        if isinstance(error, PDFPasswordIncorrect) or any(
            isinstance(arg, PDFPasswordIncorrect) for arg in error.args
        ):
            raise UnreadableDocument(
                "PDF parolayla korunuyor. Parolasız sürümü yükleyin."
            ) from error
        raise UnreadableDocument("PDF açılamadı. Dosya bozuk olabilir.") from error

    if len(empty) == len(pages):
        raise UnreadableDocument(
            "PDF'te seçilebilir metin yok, büyük olasılıkla taranmış bir belge. "
            "Taranmış belgeler henüz desteklenmiyor; Word dosyasını veya metin içeren "
            "PDF'i yükleyin."
        )
    warnings = []
    if empty:
        listed = ", ".join(map(str, empty[:10])) + (" ve diğerleri" if len(empty) > 10 else "")
        warnings.append(f"Metin bulunamayan veya çok az metin içeren sayfalar: {listed}.")

    lines = _drop_running_lines(pages)
    blocks, title = _to_blocks(lines)
    return ParsedFile(blocks, title=title, page_count=len(pages), warnings=warnings)


# --- Sayfadan satırlara ---------------------------------------------------------------


def _page_lines(page, number: int) -> list[Line]:
    words = page.extract_words(
        x_tolerance_ratio=0.15, keep_blank_chars=False, extra_attrs=["size", "fontname"]
    )
    if not words:
        return []
    gutter = _find_gutter(words)
    rows = _group_rows(words)
    if gutter is None:
        lines = [_make_line(row, number) for row in rows]
        _set_edges(lines, flow=number * 1000)
        return lines

    # Sütunu kesen satır (başlık, özet) akışı böler: önce sol, sonra sağ, sonra tam satır.
    result: list[Line] = []
    left: list[Line] = []
    right: list[Line] = []
    full: list[Line] = []
    flow = number * 1000

    def flush(*groups: list[Line]) -> None:
        nonlocal flow
        for group in groups:
            if group:
                _set_edges(group, flow)
                result.extend(group)
                group.clear()
                flow += 1

    for row in rows:
        sides = _split_row(row, gutter)
        if sides is None:
            flush(left, right)
            full.append(_make_line(row, number))
        else:
            flush(full)
            for words_on_side, column in zip(sides, (left, right), strict=True):
                if words_on_side:
                    column.append(_make_line(words_on_side, number))
    flush(full, left, right)
    return result


def _find_gutter(words: list[dict]) -> float | None:
    """Sayfa iki sütunluysa aradaki boşluğun ortasını, değilse None döndürür."""
    start, end = min(w["x0"] for w in words), max(w["x1"] for w in words)
    width = end - start
    rows = _group_rows(words)
    best: tuple[int, float] | None = None
    x = start + width * 0.4
    while x <= start + width * 0.6:
        crossing = sum(_split_row(row, x) is None for row in rows)
        # Sağ sütunun satırları aynı hizada başlar; ortalı başlıklar bunu sağlamaz.
        starts = Counter(
            round(right[0]["x0"])
            for row in rows
            if (sides := _split_row(row, x)) and (right := sides[1])
        )
        aligned = starts.most_common(1)[0][1] if starts else 0
        if aligned >= 5 and aligned > crossing * 0.5 and crossing <= len(rows) * 0.6:
            score = aligned - crossing
            if best is None or score > best[0]:
                best = (score, x)
        x += 2
    return best[1] if best else None


def _split_row(row: list[dict], x: float) -> tuple[list[dict], list[dict]] | None:
    """Satırı x'ten ikiye böler. Arada belirgin boşluk yoksa satır tam genişliktedir: None."""
    left = [w for w in row if (w["x0"] + w["x1"]) / 2 < x]
    right = [w for w in row if (w["x0"] + w["x1"]) / 2 >= x]
    if left and left[-1]["x1"] > x or right and right[0]["x0"] < x:
        return None
    if left and right and right[0]["x0"] - left[-1]["x1"] < 9:
        return None
    return left, right


def _group_rows(words: list[dict]) -> list[list[dict]]:
    rows: list[list[dict]] = []
    for word in sorted(words, key=lambda w: (w["bottom"], w["x0"])):
        # Alt kenara göre gruplama, üst simge ve farklı puntoları aynı satırda tutar.
        if rows and abs(word["bottom"] - rows[-1][0]["bottom"]) <= max(2.5, word["size"] * 0.25):
            rows[-1].append(word)
        else:
            rows.append([word])
    for row in rows:
        row.sort(key=lambda w: w["x0"])
    return rows


def _make_line(words: list[dict], page: int) -> Line:
    letters = sum(len(w["text"]) for w in words)
    bold = sum(len(w["text"]) for w in words if re.search("bold|black|semib", w["fontname"], re.I))
    return Line(
        text=" ".join(w["text"] for w in words),
        x0=words[0]["x0"],
        x1=max(w["x1"] for w in words),
        top=min(w["top"] for w in words),
        bottom=max(w["bottom"] for w in words),
        size=median(w["size"] for w in words),
        bold=bold > letters * 0.8,
        page=page,
    )


def _set_edges(lines: list[Line], flow: int) -> None:
    left, right = min(line.x0 for line in lines), max(line.x1 for line in lines)
    for line in lines:
        line.left, line.right, line.flow = left, right, flow


def _drop_running_lines(pages: list[tuple[list[Line], float]]) -> list[Line]:
    """Sayfa numaralarını ve sayfalarda tekrarlanan üst/alt bilgileri çıkarır."""

    def in_margin(line: Line, height: float) -> bool:
        return line.bottom < height * 0.1 or line.top > height * 0.9

    def key(line: Line) -> str:
        return re.sub(r"\d+", "#", line.text)

    seen = Counter(
        k for lines, height in pages for k in {key(ln) for ln in lines if in_margin(ln, height)}
    )
    repeated = {k for k, count in seen.items() if count >= max(2, len(pages) * 0.3)}
    return [
        line
        for lines, height in pages
        for line in lines
        if not (
            in_margin(line, height)
            and (key(line) in repeated or re.fullmatch(r"[-–\s]*(\d+|[ivxlc]+)[-–\s]*", line.text))
        )
    ]


# --- Satırlardan paragraflara ----------------------------------------------------------


def _to_blocks(lines: list[Line]) -> tuple[list[Block], str | None]:
    weights: Counter[float] = Counter()
    for line in lines:
        weights[round(line.size, 1)] += len(line.text)
    body_size = weights.most_common(1)[0][0]
    gaps = [
        b.top - a.top
        for a, b in zip(lines, lines[1:], strict=False)
        if a.flow == b.flow and 0 < b.top - a.top < body_size * 3
    ]
    pitch = median(gaps) if gaps else body_size * 1.2

    title, title_lines = _find_title(lines, body_size)
    blocks: list[Block] = []
    current: list[Line] = []
    in_references = False
    hanging = False

    def close() -> None:
        if current:
            blocks.append(Block(_join(current), page=current[0].page))
            current.clear()

    title_ids = {id(line) for line in title_lines}
    previous_heading: Line | None = None
    for index, line in enumerate(lines):
        if id(line) in title_ids:
            if line is title_lines[0]:  # Başlık, üstündeki dergi adından sonra kendi yerinde durur.
                close()
                blocks.append(Block(title, page=line.page))
            continue
        level = _heading_level(line, body_size)
        if level:
            close()
            continues = (
                previous_heading is not None
                and blocks[-1].heading_level
                and find_role(line.text) is None
                and number_level(line.text) is None
                and find_role(blocks[-1].text) is None
                and line.flow == previous_heading.flow
                and abs(line.size - previous_heading.size) < 0.5
                and line.top - previous_heading.top < line.size * 1.6
            )
            if continues:  # İki satıra bölünmüş başlık
                blocks[-1].text = _join_text(blocks[-1].text, line.text)
            else:
                blocks.append(Block(line.text, heading_level=level, page=line.page))
                in_references = find_role(line.text) == SectionRole.REFERENCES
                if in_references:
                    hanging = _has_hanging_indent(lines[index + 1 :])
            previous_heading = line
            continue
        previous_heading = None
        if current and _starts_paragraph(current, line, pitch, in_references, hanging):
            close()
        current.append(line)
    close()
    return blocks, title


def _find_title(lines: list[Line], body_size: float) -> tuple[str | None, list[Line]]:
    """İlk sayfadaki, gövdeden belirgin biçimde büyük en iri yazıyı çalışma başlığı sayar."""
    first = [line for line in lines if line.page == lines[0].page]
    largest = max(line.size for line in first)
    if largest < body_size * 1.2:
        return None, []
    start = next(i for i, line in enumerate(first) if abs(line.size - largest) < 0.5)
    chosen = []
    for line in first[start:]:
        if abs(line.size - largest) >= 0.5:
            break
        chosen.append(line)
    text = _join(chosen)
    if len(text.split()) > 40 or find_role(text) is not None:
        return None, []
    return text, chosen


def _heading_level(line: Line, body_size: float) -> int | None:
    text = line.text
    if (
        len(text.split()) > MAX_HEADING_WORDS
        or split_run_in(text)
        or not re.search(r"[^\W\d]", text)
    ):
        return None
    numbered = number_level(text)
    if find_role(text):
        return numbered or 1
    if text.endswith((".", ",", ";", ":", "-")):
        return None
    if line.size >= body_size * 1.12 or (line.bold and numbered):
        return numbered or 1
    return None


def _has_hanging_indent(lines: list[Line]) -> bool:
    sample = lines[:60]
    indented = sum(line.x0 > line.left + 8 for line in sample)
    flush_left = sum(line.x0 <= line.left + 2 for line in sample)
    return indented >= 2 and flush_left >= 2


def _starts_paragraph(
    current: list[Line], line: Line, pitch: float, in_references: bool, hanging: bool
) -> bool:
    previous = current[-1]
    if split_run_in(line.text):
        return True
    if in_references:
        if re.match(r"\[\d+\]", line.text):
            return True
        if re.match(r"\[\d+\]", current[0].text):
            return False
        if hanging:
            return line.x0 <= line.left + 2
    width = line.right - line.left
    ended = previous.text.endswith((".", "!", "?", ":", "”", '"'))
    if previous.flow != line.flow:  # Yeni sütun veya sayfa: cümle sürüyorsa paragraf da sürer.
        return ended and (previous.x1 < previous.right - width * 0.1 or line.x0 > line.left + 6)
    if line.top - previous.top > pitch * 1.45:
        return True
    if abs(line.size - previous.size) > 1.5:
        return True
    if line.x0 > line.left + 6 and previous.x0 <= previous.left + 3:
        return True
    return ended and previous.x1 < previous.right - width * 0.2


def _join(lines: list[Line]) -> str:
    text = lines[0].text
    for line in lines[1:]:
        text = _join_text(text, line.text)
    return text


def _join_text(text: str, following: str) -> str:
    # Satır sonunda heceden bölünmüş kelimeyi birleştir.
    if re.search(r"[^\W\d]-$", text) and following[:1].islower():
        return text[:-1] + following
    # "GPT-" ve "4" gibi, tiresi kelimeye ait olan bölünme
    if re.search(r"[^\W\d]-$", text):
        return text + following
    # Satır sonunda bölünmüş bağlantı veya DOI
    if re.search(r"(https?://|10\.\d{4,}/)\S*[/.\-_]$", text):
        return text + following
    return f"{text} {following}"
