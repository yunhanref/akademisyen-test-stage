"""Kaynakça kayıtlarını CSL-JSON alanlarına ayırır.

Yalnızca metinde görülen alan yazılır. Emin olunamayan alan boş kalır, tahmin edilmez.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from ..documents.headings import fold

YEAR = r"(?:1[5-9]|20)\d{2}"
_UPPER = "A-ZÇĞİÖŞÜÀ-ÖØ-Þ"
_LETTER = r"[^\W\d_]"

ET_AL = r"(?:ve\s+ark|vd|ve\s+diğ|ve\s+diğerleri|ve\s+arkadaşları|et\s+al)\b\.?"
_ET_AL_END = re.compile(rf"[\s,]*(?:…|\.\.\.|{ET_AL})[\s,.]*$", re.IGNORECASE)
_DOI = re.compile(r"(?:https?://(?:dx\.)?doi\.org/|\bdoi\s*:?\s*)?(10\.\d{4,9}/[^\s\"“”<>]+)", re.I)
_URL = re.compile(r"https?://[^\s<>\"“”]+", re.I)
_NUMBER = re.compile(r"^\s*(?:\[(\d{1,3})\]|\((\d{1,3})\)|(\d{1,3})[.)])\s+(?=\S)")
_NO_DATE = re.compile(r"\((?:t\.\s?y\.|n\.\s?d\.|tarihsiz)\)", re.I)
_APA_YEAR = re.compile(rf"\(({YEAR})([a-z])?(?:\s*[,/][^)]*)?\)")
_QUOTED = re.compile(r"[“\"«„]([^“”\"«»„]{5,}?)[”\"»“]")

# Cilt, sayı ve sayfanın kısaltmayla yazıldığı biçimler (IEEE, MLA, Chicago)
_VOLUME = re.compile(r"\b(?:vol|c|cilt)\b\.?\s*(\d+)", re.I)
_ISSUE = re.compile(r"(?<!Art\. )(?<!sy\. )\b(?:no|sy|sayı)\b\.?\s*(\d+(?:\s*[-–/]\s*\d+)?)", re.I)
_PAGES = re.compile(r"\b(?:pp|ss|p|s)\.\s*([A-Za-z]?\d+(?:\s*[-–—]\s*[A-Za-z]?\d+)?)", re.I)
_ARTICLE_NO = re.compile(
    r"\b(?:Art(?:icle)?\.?\s*(?:no|sy)?\.?|Makale(?:\s*no)?\.?)\s*:?\s*([A-Za-z]?\d+)", re.I
)
_BARE_ARTICLE_NO = re.compile(r",\s*([A-Za-z]?\d{3,})\s*(?=,|\.?$)")

_JOURNAL = re.compile(
    r"\b(?:journal|j|dergi\w*|review|bulletin|bülten\w*|transactions|letters|annals|archives|"
    r"mecmua\w*|quarterly)\b",
    re.I,
)
_EVENT = re.compile(
    r"\b(?:proc|proceedings|conference|symposium|workshop|kongre\w*|sempozyum\w*|konferans\w*|"
    r"bildiri\w*|çalıştay\w*)\b",
    re.I,
)
_THESIS = re.compile(
    r"\b(?:yayı(?:m|n)lanmamış\s+|unpublished\s+)?"
    r"(?:yüksek lisans|doktora|uzmanlık|sanatta yeterlik|lisansüstü|master['’]?s|doctoral|ph\.?d)"
    r"\b[^,)\]]*?\b(?:tezi?|thesis|dissertation)\b",
    re.I,
)
_IN_BOOK = re.compile(r"(?:^|[.,]\s+)(?:In|İçinde|içinde)\s*:?\s+(?=\S)|\s+içinde\b")
_EDITOR = re.compile(r"\((?:Eds?|Haz|Edt?ör(?:ler)?|Der)\.?\)\s*[,.]?\s*", re.I)

# Nokta içeren ama cümle bitirmeyen kısaltmalar
_ABBREVIATION = re.compile(
    rf"(?:\b{_LETTER}|\b(?:vs|vd|vb|dr|st|no|ed|eds|çev|haz|bkz|al|bs|vol|pp|ss))$", re.I
)


@dataclass
class ParsedReference:
    start: int
    end: int
    raw_text: str
    # Kayıttaki numara; numarasız kaynakçada None
    number: int | None = None
    fields: dict[str, Any] = field(default_factory=dict)


# --- Kayıtları ayırma ------------------------------------------------------------------


def split_entries(text: str, paragraphs: Iterable[tuple[int, int]]) -> list[ParsedReference]:
    """Kaynakça paragraflarını kayıtlara çevirir.

    Küçük harfle veya bağlantıyla başlayan satır önceki kaydın devamıdır. Yılı, bağlantısı ve
    numarası olmayan kısa satır ("Kitaplar" gibi) ara başlıktır, kayıt sayılmaz.
    """
    ranges: list[list[int]] = []
    for start, end in paragraphs:
        line = text[start:end].strip()
        if not line:
            continue
        # "van der Berg, H." küçük harfle başlar ama yeni kayıttır.
        particle = re.match(rf"(?:(?:van|von|de|der|den|di|da|la|le|el|al)\s+)+[{_UPPER}]", line)
        continues = re.match(r"(?:https?://|doi\b|10\.\d{4})", line, re.I) or (
            line[0].islower() and not particle
        )
        if ranges and continues and ranges[-1][1] + 1 == start:
            ranges[-1][1] = end
        elif len(line) >= 40 or _NUMBER.match(line) or re.search(YEAR, line) or _URL.search(line):
            ranges.append([start, end])

    entries = []
    for start, end in ranges:
        raw = " ".join(text[start:end].split())
        match = _NUMBER.match(raw)
        number = next((int(g) for g in match.groups() if g), None) if match else None
        body = raw[match.end() :] if match else raw
        entries.append(ParsedReference(start, end, raw, number, parse_fields(body)))
    return entries


# --- Alanlar -----------------------------------------------------------------------------


def parse_fields(entry: str) -> dict[str, Any]:
    """Tek kaydı APA, IEEE/MLA/Chicago (tırnaklı) veya Vancouver düzenine göre ayırır."""
    fields: dict[str, Any] = {}
    rest = _take_links(entry, fields)

    quoted = _QUOTED.search(rest)
    apa = _APA_YEAR.search(rest)
    no_date = _NO_DATE.search(rest)
    if apa and (not quoted or apa.start() < quoted.start()) and apa.start() > 0:
        _set_year(fields, apa.group(1), apa.group(2))
        _parse_apa(rest[: apa.start()], rest[apa.end() :], fields)
    elif no_date and (not quoted or no_date.start() < quoted.start()) and no_date.start() > 0:
        fields["no_date"] = True
        _parse_apa(rest[: no_date.start()], rest[no_date.end() :], fields)
    elif quoted:
        _parse_quoted(rest[: quoted.start()], quoted.group(1), rest[quoted.end() :], fields)
    else:
        _parse_vancouver(rest, fields)

    fields["type"] = _guess_type(rest, fields)
    return {key: value for key, value in fields.items() if value not in ("", None, [])}


def year_of(fields: dict[str, Any]) -> int | None:
    parts = fields.get("issued", {}).get("date-parts")
    return parts[0][0] if parts else None


def _set_year(fields: dict[str, Any], year: str, suffix: str | None = None) -> None:
    fields["issued"] = {"date-parts": [[int(year)]]}
    if suffix:
        fields["year-suffix"] = suffix


def _take_links(entry: str, fields: dict[str, Any]) -> str:
    if match := _DOI.search(entry):
        doi = match.group(1).rstrip(".,;")
        # Parantez yalnızca DOI içinde açılmışsa DOI'ye aittir: "10.1016/S0140-6736(97)11096-0"
        while doi.endswith(")") and doi.count(")") > doi.count("("):
            doi = doi[:-1].rstrip(".,;")
        fields["DOI"] = doi
        entry = entry[: match.start()] + " " + entry[match.start(1) + len(doi) :]
    if match := _URL.search(entry):
        fields["URL"] = match.group().rstrip(".,;)")
        entry = entry[: match.start()] + " " + entry[match.end() :]
        entry = re.sub(r"\b(?:Erişim adresi|Erişim|Retrieved from|Available)\s*:?\s*$", "", entry)
    return " ".join(entry.split()).strip(" ,;")


def _parse_apa(authors: str, rest: str, fields: dict[str, Any]) -> None:
    _set_authors(fields, authors)
    title, after = _split_title(rest.lstrip(" .,:"))
    fields["title"] = title
    after = after.strip()
    if not after:
        return
    if _IN_BOOK.search(after) or _EDITOR.search(after):
        _parse_chapter(re.sub(r"^(?:In|İçinde)\s*:?\s+", "", after), fields)
        return
    # "Dergi, 12(3), 45-60." veya "Dergi, 12, e1364."
    match = re.match(
        r"(?P<name>.+?),?\s+(?P<volume>\d+)\s*(?:\((?P<issue>[^)]+)\))?"
        r"(?:\s*[,:]\s*(?P<pages>[A-Za-z]?\d[^.,]*))?\s*\.?$",
        after,
    )
    if match and not re.search(r"[:]", match["name"]):
        fields["container-title"] = match["name"].strip(" ,")
        fields["volume"] = match["volume"]
        fields["issue"] = _clean_issue(match["issue"])
        _set_pages(fields, match["pages"])
    elif _VOLUME.search(after) or _PAGES.search(after):
        _parse_labelled(after, fields)
    elif _JOURNAL.search(after) or _EVENT.search(after):
        fields["container-title"] = after.strip(" .,")
    else:
        fields["publisher"] = _publisher(after)


def _parse_chapter(text: str, fields: dict[str, Any]) -> None:
    """ "A. Yazar (Ed.), Kitap adı (ss. 10-20). Yayınevi." """
    if pages := _PAGES.search(text):
        _set_pages(fields, pages.group(1))
        text = re.sub(r"\([^()]*" + re.escape(pages.group()) + r"[^()]*\)", "", text)
    if editor := _EDITOR.search(text):
        fields["editor"] = parse_authors(text[: editor.start()])[0]
        text = text[editor.end() :]
    title, after = _split_title(text)
    fields["container-title"] = re.sub(r"\s*,?\s*içinde$", "", title)
    fields["publisher"] = _publisher(after)


def _parse_quoted(authors: str, title: str, rest: str, fields: dict[str, Any]) -> None:
    _set_authors(fields, authors)
    fields["title"] = title.strip(" ,.")
    years = re.findall(rf"(?<![\d/-])({YEAR})([a-z])?(?![\d/-])", rest)
    if years:
        _set_year(fields, *years[-1])
        rest = re.sub(rf"\(?\b{years[-1][0]}{years[-1][1]}\b\)?(?!.*\b{years[-1][0]}\b)", "", rest)
    _parse_labelled(rest.strip(" ,."), fields)


def _parse_labelled(rest: str, fields: dict[str, Any]) -> None:
    """ "Dergi, c. 13, sy. 2, ss. 1–9" ve "Dergi 12, no. 3 (2020): 1–10" """
    rest = re.sub(r"^(?:in|içinde)\s*:?\s+", "", rest, flags=re.I)
    if thesis := _THESIS.search(rest):
        fields["genre"] = thesis.group()
        fields["publisher"] = rest.replace(thesis.group(), "").strip(" .,()[]")
        return
    if article := _ARTICLE_NO.search(rest):
        fields["number"] = article.group(1)
        rest = rest[: article.start()] + rest[article.end() :]
    if volume := _VOLUME.search(rest):
        fields["volume"] = volume.group(1)
    if issue := _ISSUE.search(rest):
        fields["issue"] = _clean_issue(issue.group(1))
    if pages := _PAGES.search(rest):
        _set_pages(fields, pages.group(1))
    elif pages := re.search(r":\s*([A-Za-z]?\d+(?:\s*[-–—]\s*[A-Za-z]?\d+)?)", rest):
        _set_pages(fields, pages.group(1))
    elif "number" not in fields and (bare := _BARE_ARTICLE_NO.search(rest)):
        fields["number"] = bare.group(1)

    first = min(
        (m.start() for m in (volume, issue, pages) if m),
        default=len(rest),
    )
    name = re.split(r",\s*[A-Za-z]?\d{3,}\b", rest[:first])[0].strip(" ,.(:")
    if "volume" not in fields and (tail := re.search(r"^(.*\D)\s(\d{1,4})$", name)):
        name, fields["volume"] = tail.group(1).strip(" ,"), tail.group(2)
    # "Sci. Rep." gibi kısaltmada son nokta adın parçasıdır.
    fields["container-title"] = f"{name}." if re.search(r"\w\.\s", name) else name


def _parse_vancouver(rest: str, fields: dict[str, Any]) -> None:
    """ "Walters WH, Wilder EI. Başlık. Sci Rep. 2023;13(1):14045." ve düzeni bilinmeyenler"""
    match = re.search(
        rf"(?P<year>{YEAR})[^;:.]*;\s*(?P<volume>\d+)\s*(?:\((?P<issue>[^)]+)\))?"
        r"\s*(?::\s*(?P<pages>[A-Za-z]?\d+(?:\s*[-–—]\s*[A-Za-z]?\d+)?))?",
        rest,
    )
    if match:
        _set_year(fields, match["year"])
        fields["volume"], fields["issue"] = match["volume"], _clean_issue(match["issue"])
        _set_pages(fields, match["pages"])
        head = rest[: match.start()].strip()
        authors, _, remainder = head.partition(". ")
        _set_authors(fields, authors)
        fields["title"], container = _split_title(remainder)
        fields["container-title"] = container.strip(" .,")
        return

    # Düzen tanınmadı. Yalnızca yazar ve yıl gibi açıkça görünenler alınır.
    years = re.findall(rf"(?<![\d/.-])({YEAR})([a-z])?(?![\d/-])", rest)
    if years:
        _set_year(fields, *years[-1])
    # IEEE kitap: "A. Yazar ve B. Yazar, Kitap adı. Ankara: Yayınevi, 2020."
    initials = rf"(?:[{_UPPER}]\.[\s-]?)+"
    name = rf"{initials}\s*[{_UPPER}][\w'’-]+(?:\s[{_UPPER}][\w'’-]+)?"
    book = re.match(
        rf"((?:{name}(?:\s*(?:,\s*(?:ve|and)|,|ve|and|&)\s*(?={initials}))?)+),\s+", rest
    )
    if book:
        _set_authors(fields, book.group(1))
        fields["title"], after = _split_title(rest[book.end() :])
        fields["publisher"] = _publisher(re.sub(rf",?\s*{YEAR}[a-z]?\s*\.?$", "", after))


def _split_title(text: str) -> tuple[str, str]:
    """İlk cümle sonuna kadar olan bölümü ayırır; kısaltmalardaki noktada durmaz."""
    for match in re.finditer(r"([.?!…])\s+(?=\S)", text):
        before = text[: match.start()]
        if match.group(1) == "." and (
            _ABBREVIATION.search(before) or before.count("(") > before.count(")")
        ):
            continue
        keep = match.group(1) if match.group(1) in "?!" else ""
        return before.strip() + keep, text[match.end() :]
    return text.strip(" ."), ""


def _clean_issue(value: str | None) -> str | None:
    return re.sub(r"^(?:no|sy|sayı|s)\.?\s*", "", value.strip(), flags=re.I) if value else None


def _set_pages(fields: dict[str, Any], value: str | None) -> None:
    if not value:
        return
    value = re.sub(r"\s*[-–—]+\s*", "-", value.strip(" ."))
    # Aralık değilse makale numarası olabilir; tek sayfa da aynı alanda tutulur.
    fields["page" if "-" in value else "number"] = value


def _publisher(text: str) -> str:
    text = re.sub(r"^\([^)]*\)\s*[.,]?", "", text.strip())
    return text.strip(" .,")


def _guess_type(entry: str, fields: dict[str, Any]) -> str:
    container = fields.get("container-title", "")
    if thesis := _THESIS.search(entry):
        fields.setdefault("genre", thesis.group())
        # "Başlık [Yüksek lisans tezi, X Üniversitesi]" biçiminde kurum köşeli ayraçtadır.
        title = re.split(r"\s*[\[(](?=[^\])]*" + re.escape(thesis.group()) + ")", fields["title"])
        if len(title) > 1:
            fields["title"] = title[0].strip(" .")
            school = title[1].replace(thesis.group(), "").strip(" .,()[]")
            fields["publisher"] = school or fields.get("publisher")
        return "thesis"
    if fields.get("editor"):
        return "chapter"
    if _EVENT.search(container):
        return "paper-conference"
    if container and _IN_BOOK.search(entry):
        return "chapter"
    if container and (fields.get("volume") or _JOURNAL.search(container)):
        return "article-journal"
    if container:
        return "article"
    if fields.get("URL") and not fields.get("DOI"):
        return "webpage"
    return "book" if fields.get("publisher") else "document"


# --- Yazarlar ----------------------------------------------------------------------------


def _set_authors(fields: dict[str, Any], text: str) -> None:
    fields["author"], shortened = parse_authors(text)
    if shortened:
        fields["authors-shortened"] = True


def parse_authors(text: str) -> tuple[list[dict[str, str]], bool]:
    """Yazarları ve listenin "vd." ile kısaltılıp kısaltılmadığını döndürür."""
    text = re.sub(r"\s*\((?:Eds?|Haz|Der|Çev)\.?\)", "", text).strip(" ,;:")
    text = text if re.search(rf"\b{_LETTER}\.$", text) else text.rstrip(".")
    shortened = bool(_ET_AL_END.search(text))
    text = _ET_AL_END.sub("", text).strip(" ,")
    if not text:
        return [], shortened

    initials = rf"(?:[{_UPPER}][a-zçğıöşü]?\.[\s-]*)+"
    joint = r"(?:\s*[,;]?\s*(?:&|\bve\b|\band\b|…|\.\.\.)\s*|\s*[,;]\s*)"

    # APA: "Yılmaz, A. B., Demir, C., & Kaya, D."
    pair = rf"([^,;&]+?),\s*({initials})"
    if re.fullmatch(rf"{pair}(?:{joint}{pair})*{joint}?", text):
        found = re.findall(rf"(?:^|{joint}){pair}(?={joint}|$)", text)
        if found:
            return [_person(family, given) for family, given in found], shortened
    # IEEE: "A. B. Yılmaz, C. Demir ve D. Kaya"
    names = [part for part in re.split(joint, text) if part]
    if all(re.match(rf"{initials}\s*\S", part) for part in names):
        people = [re.match(rf"({initials})\s*(.+)", part) for part in names]
        return [_person(m.group(2), m.group(1)) for m in people if m], shortened
    # Vancouver: "Yılmaz AB, Demir C"
    if all(re.fullmatch(rf"\S.*?\s[{_UPPER}]{{1,3}}", part) for part in names):
        people = [part.rsplit(" ", 1) for part in names]
        return [_person(f, " ".join(f"{c}." for c in g)) for f, g in people], shortened
    # Chicago, MLA: "Yılmaz, Ali ve Veli Demir"
    match = re.fullmatch(
        rf"([{_UPPER}][\w'’-]+(?:\s[{_UPPER}][\w'’-]+)?),\s+"
        rf"([{_UPPER}][\w.'’-]+(?:\s[{_UPPER}][\w.'’-]*)*)(?:{joint}(.+))?",
        text,
    )
    if match:
        people = [_person(match.group(1), match.group(2))]
        for part in re.split(joint, match.group(3) or ""):
            if part.strip():
                given, _, family = part.strip().rpartition(" ")
                people.append(_person(family, given))
        return people, shortened
    # Kurum adı bölünmez: "Sanayi ve Teknoloji Bakanlığı"
    return [{"literal": text}], shortened


def _person(family: str, given: str) -> dict[str, str]:
    return {"family": family.strip(" ,."), "given": " ".join(given.split()).strip(" ,")}


def family_names(fields: dict[str, Any]) -> list[str]:
    return [person.get("family") or person["literal"] for person in fields.get("author", [])]


def short_label(fields: dict[str, Any], raw_text: str, number: int | None = None) -> str:
    """Kullanıcıya gösterilen kısa ad: "[3]" veya "Yılmaz ve Demir, 2020" """
    if number is not None:
        return f"[{number}]"
    names = family_names(fields)
    if not names:
        return raw_text[:60]
    who = names[0]
    if len(names) == 2:
        who = " ve ".join(names)
    elif len(names) > 2 or fields.get("authors-shortened"):
        who += " vd."
    year = year_of(fields)
    return f"{who}, {year or 't.y.'}{fields.get('year-suffix', '')}"


# --- Eksik alanlar -------------------------------------------------------------------------

FIELD_LABELS = {
    "author": "yazar",
    "title": "başlık",
    "issued": "yıl",
    "container-title": "dergi veya kitap adı",
    "volume": "cilt",
    "page": "sayfa veya makale numarası",
    "publisher": "yayınevi veya kurum",
}
_REQUIRED = {
    "article-journal": ["container-title", "volume", "page"],
    "chapter": ["container-title", "publisher"],
    "paper-conference": ["container-title"],
    "book": ["publisher"],
    "thesis": ["publisher"],
}


def missing_fields(fields: dict[str, Any]) -> list[str]:
    """Yayın türüne göre zorunlu olup metinde bulunmayan alanlar."""
    required = ["author", "title", "issued", *_REQUIRED.get(fields.get("type", ""), [])]
    present = set(fields)
    if fields.get("number"):
        present.add("page")
    if fields.get("no_date"):
        present.add("issued")
    return [name for name in required if name not in present]


def same_work(a: dict[str, Any], b: dict[str, Any]) -> bool:
    if a.get("DOI") and b.get("DOI"):
        return a["DOI"].lower() == b["DOI"].lower()
    title = fold(a.get("title", ""))
    return bool(title) and title == fold(b.get("title", "")) and year_of(a) == year_of(b)
