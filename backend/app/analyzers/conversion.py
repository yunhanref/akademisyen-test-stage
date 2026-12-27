"""Atıfları ve kaynakçayı başka bir stile çevirir. Yapay zekâ kullanmaz.

Belgede bulunmayan bilgi eklenmez; eksikler ayrıca bildirilir.
"""

import re
import warnings
from dataclasses import dataclass, field
from enum import StrEnum
from html import escape, unescape
from typing import Any

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from citeproc import (
        Citation,
        CitationItem,
        CitationStylesBibliography,
        CitationStylesStyle,
        formatter,
    )
    from citeproc.source.json import CiteProcJSON
    from citeproc_styles import get_style_filepath

from .citations import AUTHOR_DATE, NUMERIC
from .citations import Citation as FoundCitation
from .references import FIELD_LABELS, ParsedReference, family_names, missing_fields, year_of


class CitationStyle(StrEnum):
    APA = "apa"
    IEEE = "ieee"


_CSL_FIELDS = {
    "type", "title", "author", "editor", "container-title", "volume", "issue", "page", "number",
    "publisher", "genre", "issued", "DOI", "URL",
}  # fmt: skip
# Kütüphanenin ürettiği "&" ile başlıktaki "&" karışmasın diye geçici işaretler
_AMPERSAND, _OTHERS = "\ue000", "\ue001"


@dataclass
class ConvertedReference:
    reference: ParsedReference
    number: int | None
    # (metin, italik mi)
    parts: list[tuple[str, bool]]
    missing: list[str] = field(default_factory=list)
    # Alanları ayırt edilemeyen kayıt çevrilmez, özgün hâliyle verilir.
    converted: bool = True


@dataclass
class ConvertedCitation:
    citation: FoundCitation
    text: str
    # Kaynakçada karşılığı olmayan atıf çevrilmez.
    converted: bool = True


@dataclass
class Conversion:
    references: list[ConvertedReference]
    citations: list[ConvertedCitation]


def convert(
    references: list[ParsedReference],
    citations: list[FoundCitation],
    style: CitationStyle,
    language: str | None,
) -> Conversion:
    turkish = language != "en"
    if style == CitationStyle.IEEE:
        ordered = _by_appearance(references, citations)
        numbers = {id(entry): index for index, entry in enumerate(ordered, start=1)}
        suffixes: dict[int, str] = {}
    else:
        ordered = sorted(references, key=_alphabetical)
        numbers = {}
        suffixes = _year_suffixes(ordered)

    converted = []
    for entry in ordered:
        number = numbers.get(id(entry))
        if not _is_convertible(entry):
            text = re.sub(r"^\s*(?:\[\d+\]|\(\d+\)|\d+[.)])\s+", "", entry.raw_text)
            converted.append(ConvertedReference(entry, number, [(text, False)], converted=False))
            continue
        parts = _format(entry, style, turkish, suffixes.get(id(entry), ""))
        missing = [FIELD_LABELS[name] for name in missing_fields(entry.fields)]
        if entry.fields.get("authors-shortened"):
            missing.insert(0, "yazarların tamamı")
        converted.append(ConvertedReference(entry, number, parts, missing))
    return Conversion(
        converted, [_convert_citation(c, style, turkish, numbers, suffixes) for c in citations]
    )


# --- Sıra ve ekler ----------------------------------------------------------------------


def _is_convertible(entry: ParsedReference) -> bool:
    return bool(entry.fields.get("title")) and entry.fields.get("type") != "document"


def _by_appearance(
    references: list[ParsedReference], citations: list[FoundCitation]
) -> list[ParsedReference]:
    """IEEE numaraları metindeki ilk atıf sırasını izler; atıf almayanlar sona kalır."""
    ordered: dict[int, ParsedReference] = {}
    for citation in citations:
        for target in citation.targets:
            for entry in target.matches:
                ordered.setdefault(id(entry), entry)
    for entry in references:
        ordered.setdefault(id(entry), entry)
    return list(ordered.values())


_ORDER = {c: i for i, c in enumerate("aâbcçdefgğhıiîjklmnoöpqrsştuüûvwxyz")}


def _alphabetical(entry: ParsedReference) -> tuple[Any, ...]:
    """Türk alfabesi sırası: "Ç" harfi "C"den, "İ" harfi "I"dan sonra gelir."""
    names = " ".join(family_names(entry.fields)) or entry.fields.get("title") or entry.raw_text
    lowered = names.replace("I", "ı").replace("İ", "i").lower()
    key = [_ORDER.get(c, 100 + ord(c)) if c.isalpha() else -1 for c in lowered]
    return key, year_of(entry.fields) or 0, entry.fields.get("year-suffix", ""), entry.start


def _year_suffixes(ordered: list[ParsedReference]) -> dict[int, str]:
    """Metinde aynı görünecek kayıtlara 2020a, 2020b eklerini verir."""
    groups: dict[tuple[str, int | None], list[ParsedReference]] = {}
    for entry in ordered:
        if family_names(entry.fields):
            who = _who(entry, " ve ", " vd.")
            groups.setdefault((who, year_of(entry.fields)), []).append(entry)
    return {
        id(entry): chr(ord("a") + index % 26)
        for group in groups.values()
        if len(group) > 1
        for index, entry in enumerate(group)
    }


# --- Kaynakça ---------------------------------------------------------------------------


def _format(
    entry: ParsedReference, style: CitationStyle, turkish: bool, suffix: str
) -> list[tuple[str, bool]]:
    def clean(value: Any) -> Any:
        if isinstance(value, str):
            return escape(value.replace("&", _AMPERSAND), quote=False)
        if isinstance(value, list):
            return [clean(item) for item in value]
        return {k: clean(v) for k, v in value.items()} if isinstance(value, dict) else value

    data = {k: clean(v) for k, v in entry.fields.items() if k in _CSL_FIELDS}
    if entry.fields.get("authors-shortened"):
        data["author"] = [*data.get("author", []), {"literal": _OTHERS}, {"literal": _OTHERS}]
    if "number" in data and data["type"] == "article-journal":
        # IEEE stili makale numarasını "number", APA stili "page" alanında arar.
        data.setdefault("page", data["number"])
    data |= {"id": "x", "language": "tr" if turkish else "en"}

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        csl = CitationStylesStyle(
            get_style_filepath(style.value), validate=False, locale="tr-TR" if turkish else "en-US"
        )
        bibliography = CitationStylesBibliography(csl, CiteProcJSON([data]), formatter.html)
        bibliography.register(Citation([CitationItem("x")]))
        html = str(bibliography.bibliography()[0])
    return _parts(_polish(html, entry.fields, style, turkish, suffix))


def _polish(
    html: str, fields: dict[str, Any], style: CitationStyle, turkish: bool, suffix: str
) -> str:
    html = re.sub(r"^\[1\]\s*", "", html)
    if "-" in (pages := fields.get("page", "")):
        # Türkçe yerel ayar sayfa aralığını kısa çizgiyle yazıyor. DOI'ye dokunulmaz.
        html = re.sub(rf"(?<=[\s:]){re.escape(pages)}(?=[,.])", pages.replace("-", "–"), html)
    others = " vd." if turkish else " et al."
    html = re.sub(rf"(?:[\s,]*(?:&amp;|\bve\b|\band\b)?[\s,]*{_OTHERS}\.?)+", others, html)
    if turkish:
        html = re.sub(r",?\s*&amp;\s*", " ve ", html)
        html = html.replace("Art. sy.", "Makale no.")
        # Türkçede son yazardan önce virgül konmaz; başlıktaki virgüllere dokunulmaz.
        authors, mark, rest = html.partition("“")
        html = re.sub(r",\s+ve\s", " ve ", authors) + mark + rest
    # Stil, numarası olmayan tezde boş bir "(Publication)" bırakıyor.
    html = html.replace(" (Publication)", "")
    if style == CitationStyle.IEEE:
        html = html.replace("”,", ",”")
    else:
        if "issued" not in fields and not fields.get("no_date"):
            # "t.y." yayının tarihsiz olduğunu söyler; oysa yalnızca bilgi eksik.
            html = re.sub(r"\((?:t\.y\.|n\.d\.)\)", "([yıl eksik])", html, count=1)
        if suffix:
            year = str(year_of(fields) or "")
            html = re.sub(rf"\(({year or 't.y.|n.d.'})", rf"(\1{suffix}", html, count=1)
    return html.replace(_AMPERSAND, "&amp;")


def _parts(html: str) -> list[tuple[str, bool]]:
    parts, italic = [], False
    for piece in re.split(r"(</?\w+[^>]*>)", html):
        if piece == "<i>" or piece == "</i>":
            italic = piece == "<i>"
        elif piece and not re.fullmatch(r"</?\w+[^>]*>", piece):
            parts.append((unescape(unescape(piece)), italic))
    return parts


# --- Metin içi atıf ---------------------------------------------------------------------


def _who(entry: ParsedReference, joint: str, others: str) -> str:
    names = family_names(entry.fields)
    if not names:
        return f"“{entry.fields.get('title', '')}”"
    if len(names) > 2 or entry.fields.get("authors-shortened"):
        return names[0] + others
    return joint.join(names)


_LOCATOR = re.compile(r",\s*((?:s|ss|p|pp)\.\s*\d+(?:\s*[-–—]\s*\d+)?)")


def _convert_citation(
    citation: FoundCitation,
    style: CitationStyle,
    turkish: bool,
    numbers: dict[int, int],
    suffixes: dict[int, str],
) -> ConvertedCitation:
    entries = [target.matches[0] for target in citation.targets if len(target.matches) == 1]
    if len(entries) != len(citation.targets):
        return ConvertedCitation(citation, citation.raw_text, converted=False)
    target_format = NUMERIC if style == CitationStyle.IEEE else AUTHOR_DATE
    if citation.format == target_format == AUTHOR_DATE:
        return ConvertedCitation(citation, citation.raw_text)

    locator = _LOCATOR.search(citation.raw_text)
    page = f", {locator.group(1)}" if locator and len(entries) == 1 else ""
    if style == CitationStyle.IEEE:
        text = _number_ranges(sorted({numbers[id(entry)] for entry in entries}), page)
        if citation.format == AUTHOR_DATE and not citation.raw_text.startswith("("):
            # Cümlenin parçası olan yazar adı kalır: "Aczél vd. (2021)" yerine "Aczél vd. [1]"
            text = f"{citation.raw_text[: citation.raw_text.rindex('(')].rstrip()} {text}"
        return ConvertedCitation(citation, text)

    joint, others = (" ve ", " vd.") if turkish else (" & ", " et al.")
    pieces = []
    for entry in sorted(entries, key=_alphabetical):
        year = year_of(entry.fields)
        if year is None:
            unknown = "t.y." if turkish else "n.d."
            when = unknown if entry.fields.get("no_date") else "[yıl eksik]"
        else:
            when = f"{year}{suffixes.get(id(entry), '')}"
        pieces.append(f"{_who(entry, joint, others)}, {when}")
    return ConvertedCitation(citation, f"({'; '.join(dict.fromkeys(pieces))}{page})")


def _number_ranges(numbers: list[int], page: str) -> str:
    """[1, 2, 3, 5] için "[1]–[3], [5]"."""
    groups: list[list[int]] = []
    for number in numbers:
        if groups and groups[-1][-1] + 1 == number:
            groups[-1].append(number)
        else:
            groups.append([number])
    texts = []
    for group in groups:
        if len(group) > 2:
            texts.append(f"[{group[0]}]–[{group[-1]}]")
        else:
            texts += [f"[{number}{page}]" for number in group]
    return ", ".join(texts)
