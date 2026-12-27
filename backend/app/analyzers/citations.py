"""Metin içi atıfları bulur ve kaynakça kayıtlarıyla eşleştirir."""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from ..documents.headings import fold
from .references import ET_AL, YEAR, ParsedReference, family_names, year_of

NUMERIC, AUTHOR_DATE = "numeric", "author_date"

_UPPER = "A-ZÇĞİÖŞÜÀ-ÖØ-Þ"
# "[3]", "[3, 5–7]", "[3, s. 12]" ve "[5]–[7]"
_NUMBERS = r"\d{1,3}(?:\s*[-–—,;]\s*\d{1,3})*"
_LOCATOR = r"(?:\s*,\s*(?:s|ss|p|pp|böl|bölüm|chap)\.?\s*\d+(?:\s*[-–—]\s*\d+)?)?"
_NUMERIC = re.compile(rf"\[\s*{_NUMBERS}{_LOCATOR}\s*\](?:\s*[-–—]\s*\[\s*\d{{1,3}}\s*\])?")

_YEARS = rf"(?:{YEAR}|t\.\s?y\.|n\.\s?d\.)[a-z]?\b"
_PARENTHESIS = re.compile(rf"\(([^()]*{_YEARS}[^()]*)\)")
_WORD = rf"(?:(?:van|von|de|der|den|di|da|la|le|el|al|bin)\s+)*[{_UPPER}][\w'’.-]*[\w]"
_NAME = rf"{_WORD}(?:\s+{_WORD}){{0,5}}"
# "Yılmaz ve Demir’in (2020)", "Aczél vd. (2021)"
_NARRATIVE = re.compile(
    rf"(?P<names>{_NAME}(?:\s*,\s*{_NAME})*(?:\s*,?\s*(?:ve|and|&)\s+{_NAME})?)"
    rf"(?P<etal>\s*,?\s*{ET_AL}(?:['’]\w+)?)?\s*\((?P<years>{_YEARS}[^()]*)\)"
)
_PREFIX = re.compile(
    r"^(?:bkz|bk|örn|örneğin|ayrıca bkz|see|see also|e\.g|cf|krş)\b[.,:]*\s*", re.I
)
_SECONDARY = re.compile(r"\b(?:akt|aktaran|as cited in|cited in)\b\.?[,:]?\s*", re.I)
_YEAR_TOKEN = re.compile(rf"(?<![\d.])({YEAR})([a-z])?\b|\b(t\.\s?y\.|n\.\s?d\.)")
_SUFFIX = re.compile(r"['’]\w+$")
_MONTHS = set(
    "ocak subat mart nisan mayis haziran temmuz agustos eylul ekim kasim aralik january february "
    "march april may june july august september october november december".split()
)


@dataclass
class Target:
    """Atfın gösterdiği tek kaynak."""

    label: str
    number: int | None = None
    names: list[str] = field(default_factory=list)
    year: int | None = None
    suffix: str | None = None
    # Metinde açık atıf biçimi var mı; yoksa rastlantısal bir "Ad (yıl)" olabilir.
    certain: bool = True
    matches: list[ParsedReference] = field(default_factory=list)
    # Yazarı aynı, yılı farklı kayıtlar
    other_years: list[ParsedReference] = field(default_factory=list)


@dataclass
class Citation:
    start: int
    end: int
    raw_text: str
    format: str
    targets: list[Target]


def find_citations(
    text: str, paragraphs: Iterable[tuple[int, int]], references: list[ParsedReference]
) -> list[Citation]:
    """Atıfları metindeki sırayla döndürür; her hedefi kaynakçayla eşleştirir."""
    paragraphs = list(paragraphs)
    numeric = [c for start, end in paragraphs for c in _numeric(text, start, end)]
    dated = [c for start, end in paragraphs for c in _author_date(text, start, end, references)]
    if any(entry.number is not None for entry in references):
        # Numaralı kaynakçada "Dünya Savaşı (1939)" atıf değildir; açık olanlar kalır.
        dated = [c for c in dated if any(t.matches for t in c.targets)]
    elif dated and any(t.matches for c in dated for t in c.targets):
        numeric = []
    elif numeric:
        # Word'ün otomatik numarası metne geçmez; sıra numarayı verir.
        for position, entry in enumerate(references, start=1):
            entry.number = position

    by_number: dict[int, list[ParsedReference]] = {}
    for entry in references:
        if entry.number is not None:
            by_number.setdefault(entry.number, []).append(entry)
    for citation in numeric:
        for target in citation.targets:
            target.matches = by_number.get(target.number or 0, [])
    return sorted([*numeric, *dated], key=lambda c: c.start)


# --- Numaralı ---------------------------------------------------------------------------


def _numeric(text: str, start: int, end: int) -> Iterable[Citation]:
    for match in _NUMERIC.finditer(text, start, end):
        numbers = expand_numbers(match.group())
        if numbers:
            targets = [Target(f"[{n}]", number=n) for n in numbers]
            yield Citation(match.start(), match.end(), match.group(), NUMERIC, targets)


def expand_numbers(raw: str) -> list[int]:
    """ "[3, 5–7]" için [3, 5, 6, 7]. Atıf olamayacak değerlerde boş liste döner."""
    raw = re.sub(r",\s*(?:s|ss|p|pp|böl|bölüm|chap)\.?\s*\d+(?:\s*[-–—]\s*\d+)?", "", raw)
    raw = re.sub(r"\]\s*[-–—]\s*\[", "-", raw).strip("[] ")
    numbers: list[int] = []
    for part in re.split(r"[,;]", raw):
        low, _, high = re.sub(r"[–—]", "-", part).partition("-")
        first, last = int(low), int(high or low)
        if first == 0 or last < first or last - first > 100:
            return []  # "[0, 1]" gibi aralıklar matematiktir.
        numbers.extend(range(first, last + 1))
    return list(dict.fromkeys(numbers))


# --- Yazar–yıl --------------------------------------------------------------------------


def _author_date(
    text: str, start: int, end: int, references: list[ParsedReference]
) -> Iterable[Citation]:
    taken: list[tuple[int, int]] = []
    for match in _NARRATIVE.finditer(text, start, end):
        etal = bool(match["etal"])
        found = _narrative_names(match["names"], etal, match["years"], references)
        if found is None:
            continue
        names, offset, certain = found
        targets = _targets(names, match["years"], etal, certain, references)
        if targets:
            begin = match.start() + offset
            taken.append((match.start("years"), match.end()))
            raw = text[begin : match.end()]
            yield Citation(begin, match.end(), raw, AUTHOR_DATE, targets)

    for match in _PARENTHESIS.finditer(text, start, end):
        if any(a <= match.start(1) < b for a, b in taken):
            continue
        targets = []
        for piece in match.group(1).split(";"):
            targets += _parenthetical(piece, references)
        if targets:
            yield Citation(match.start(), match.end(), match.group(), AUTHOR_DATE, targets)


def _narrative_names(
    raw: str, etal: bool, years: str, references: list[ParsedReference]
) -> tuple[list[str], int, bool] | None:
    """Yazar adlarını cümlenin önceki büyük harfli sözcüklerinden ayırır: "Ayrıca Yılmaz" """
    year = _YEAR_TOKEN.search(years)
    wanted = int(year.group(1)) if year and year.group(1) else None
    starts = [0, *(m.end() for m in re.finditer(r"\s+", raw))]
    options = [(offset, split_names(raw[offset:])) for offset in starts]
    options = [(offset, names) for offset, names in options if names]
    for same_year in (True, False):
        for offset, names in options:
            for entry in references:
                if _same_authors(names, entry) and (
                    not same_year or year_of(entry.fields) == wanted
                ):
                    return names, offset, True
    if not options:
        return None
    # Kaynakçada yok: "ve" ile bağlanan son iki ad veya yalnızca son sözcük alınır.
    offset, names = next((o for o in options if len(o[1]) > 1), options[-1])
    if fold(names[-1]) in _MONTHS or len(names[-1]) < 3:
        return None
    # "İkinci Dünya Savaşı (1939)" gibi uzun adlar yazar değildir.
    if not etal and len(names) == 1 and len(raw.split()) > 2:
        return None
    return names, offset, etal


def _parenthetical(piece: str, references: list[ParsedReference]) -> list[Target]:
    piece = _PREFIX.sub("", piece.strip())
    if secondary := list(_SECONDARY.finditer(piece)):
        # "Bloom, 1956, akt. Demir, 2019": kaynakçada yalnızca okunan kaynak bulunur.
        piece = piece[secondary[-1].end() :]
    year = _YEAR_TOKEN.search(piece)
    if not year or year.start() == 0:
        return []
    head = piece[: year.start()]
    shortened = re.search(rf"[\s,]*{ET_AL}[\s,]*$", head, re.I)
    names = split_names(head[: shortened.start()] if shortened else head)
    if not names or not re.match(rf"{_WORD}$|{_WORD}\s", names[0]):
        return []
    known = any(_same_authors(names, entry) for entry in references)
    # Virgülsüz "(Ocak 2020)" yalnızca kaynakçada böyle bir yazar varsa atıftır.
    if not known and not (head.rstrip().endswith(",") or shortened):
        return []
    if not known and any(set(fold(name).split()) & _MONTHS for name in names):
        return []
    if not known and any(len(name.split()) > 6 for name in names):
        return []
    return _targets(names, piece[year.start() :], bool(shortened), True, references)


def _targets(
    names: list[str], years: str, etal: bool, certain: bool, references: list[ParsedReference]
) -> list[Target]:
    # Sayfa numarası yıl sanılmasın: "2020, s. 1998"
    years = re.sub(r"\b(?:s|ss|p|pp)\.\s*\d+(?:\s*[-–—]\s*\d+)?", "", years)
    who = names[0] if len(names) == 1 else " ve ".join([", ".join(names[:-1]), names[-1]])
    targets = []
    last_year = None
    for match in re.finditer(rf"{_YEAR_TOKEN.pattern}|(?<=,)\s*([b-z])\b", years):
        if match.group(4):
            if last_year is None:
                continue
            year, suffix = last_year, match.group(4)
        else:
            year = int(match.group(1)) if match.group(1) else None
            suffix = match.group(2)
        last_year = year
        label = f"{who}{' vd.' if etal else ''}, {year or 't.y.'}{suffix or ''}"
        target = Target(label, names=names, year=year, suffix=suffix, certain=certain)
        same = [entry for entry in references if _same_authors(names, entry)]
        target.matches = [
            entry
            for entry in same
            if year_of(entry.fields) == year
            and (suffix is None or entry.fields.get("year-suffix") in (suffix, None))
        ]
        if len(target.matches) > 1:
            # "Yılmaz, 2020" önce tek yazarlı kayıttır, "Yılmaz ve Kaya, 2020" değil.
            exact = [e for e in target.matches if _author_count_fits(len(names), etal, e)]
            target.matches = exact or target.matches
        target.other_years = [] if target.matches else same
        targets.append(target)
    return targets


def _author_count_fits(cited: int, etal: bool, entry: ParsedReference) -> bool:
    known = len(family_names(entry.fields))
    shortened = known > 2 or entry.fields.get("authors-shortened", False)
    return shortened if etal else known == cited and not entry.fields.get("authors-shortened")


def split_names(raw: str) -> list[str]:
    parts = re.split(r"\s*(?:,|&|\bve\b|\band\b)\s*", raw.strip(" ,"))
    names = [_SUFFIX.sub("", part).strip(" ,.") for part in parts]
    # Baş harfler ayırt edici değildir: "A. Yılmaz" ve "Yılmaz, A."
    names = [re.sub(rf"^(?:[{_UPPER}]\.\s*)+", "", name) for name in names]
    return [name for name in names if len(name) > 1]


def _same_authors(names: list[str], entry: ParsedReference) -> bool:
    families = family_names(entry.fields)
    if not families:
        return False
    whole = " ve ".join(names) if len(names) > 1 else names[0]
    if _same_name(whole, families[0]):
        return True  # Kurum adında "ve" olabilir: "Sanayi ve Teknoloji Bakanlığı"
    if not _same_name(names[0], families[0]):
        return False
    known = min(len(names), len(families))
    return all(_same_name(names[i], families[i]) for i in range(1, known)) and (
        len(names) <= len(families) or bool(entry.fields.get("authors-shortened"))
    )


def _same_name(cited: str, family: str) -> bool:
    a, b = fold(cited), fold(family)
    if a == b:
        return True
    # "Kaya Yılmaz" yerine "Yılmaz": iki soyadlı yazarlarda sık görülür.
    if len(b.split()) == 2 and a == b.split()[1] and len(a) > 3:
        return True
    # "TÜİK": harfleri kurum adında sırayla geçen kısaltma
    if cited.isupper() and 2 <= len(cited) <= 8 and " " in b and a[0] == b[0]:
        rest = iter(b)
        return all(letter in rest for letter in a)
    return False
