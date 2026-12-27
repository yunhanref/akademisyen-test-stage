"""Kaynakça künyelerini Crossref ve OpenAlex kayıtlarıyla karşılaştırır.

Bulunamayan kaynak sahte sayılmaz: Türkçe yayınların çoğu bu dizinlerde yer almaz.
"""

import re
from dataclasses import dataclass, field
from typing import Any

from rapidfuzz import fuzz

from ..documents.headings import fold
from ..models import VerificationStatus
from ..sources import SourceClient, SourceRecord, SourceUnavailable
from .references import FIELD_LABELS, family_names, year_of

SAME_TITLE = 90
OTHER_WORK = 60


@dataclass
class Verification:
    status: VerificationStatus
    # Durumun nedeni, kullanıcı için
    note: str
    record: SourceRecord | None = None
    # {"field", "label", "document", "source"}
    differences: list[dict[str, str]] = field(default_factory=list)
    # Belgede bulunmayan, kaynakta bulunan bilgiler
    additions: list[dict[str, str]] = field(default_factory=list)
    doi_unregistered: bool = False

    def as_dict(self) -> dict[str, Any]:
        record = self.record
        return {
            "note": self.note,
            "differences": self.differences,
            "additions": self.additions,
            "doi_unregistered": self.doi_unregistered,
            "source": record.source if record else None,
            "title": record.title if record else None,
            "url": f"https://doi.org/{record.doi}" if record and record.doi else None,
            "retracted": bool(record and record.retracted),
            "retraction_notice": (
                f"https://doi.org/{record.retraction_notice}"
                if record and record.retraction_notice
                else None
            ),
        }


UNREACHABLE = "Veri kaynaklarına ulaşılamadı. Daha sonra yeniden deneyin."


def verify(fields: dict[str, Any], client: SourceClient) -> Verification:
    doi = fields.get("DOI")
    unregistered = False
    if doi:
        try:
            record = client.crossref_by_doi(doi)
            if record is None:
                if client.doi_exists(doi):
                    record = client.openalex_by_doi(doi)
                    if record is None:
                        return Verification(
                            VerificationStatus.UNCHECKED,
                            "DOI kayıtlı ama künyesi incelenen veri kaynaklarında yok.",
                        )
                else:
                    unregistered = True
        except SourceUnavailable:
            return Verification(VerificationStatus.UNCHECKED, UNREACHABLE)
        if record:
            return _compare(fields, record)

    if not fields.get("title"):
        if unregistered:
            return Verification(
                VerificationStatus.NOT_FOUND, "Bu DOI kayıtlı değil.", doi_unregistered=True
            )
        return Verification(
            VerificationStatus.UNCHECKED, "Kaydın başlığı ayırt edilemediği için aranamadı."
        )

    record, reached_all = _search(fields, client)
    if record:
        result = _compare(fields, record)
        result.doi_unregistered = unregistered
        return result
    if unregistered:
        note = "Bu DOI kayıtlı değil."
        if reached_all:
            note += " Başlıkla aramada da eşleşen yayın bulunamadı."
        return Verification(VerificationStatus.NOT_FOUND, note, doi_unregistered=True)
    if not reached_all:
        return Verification(VerificationStatus.UNCHECKED, UNREACHABLE)
    return Verification(
        VerificationStatus.NOT_FOUND,
        "Crossref ve OpenAlex'te bulunamadı. Bu, kaynağın sahte olduğunu göstermez: "
        "Türkçe yayınlar, kitaplar ve tezler bu dizinlerde çoğu zaman yer almaz.",
    )


def _search(fields: dict[str, Any], client: SourceClient) -> tuple[SourceRecord | None, bool]:
    """Eşleşen kaydı ve bütün kaynaklara ulaşılıp ulaşılamadığını döndürür."""
    reached_all = True
    query = " ".join([fields["title"], *family_names(fields)[:1], str(year_of(fields) or "")])
    for search in (
        lambda: client.crossref_search(query),
        lambda: client.openalex_search(fields["title"]),
    ):
        try:
            matches = [record for record in search() if _is_same_work(fields, record)]
        except SourceUnavailable:
            reached_all = False
            continue
        if matches:
            return max(matches, key=lambda r: _title_score(fields["title"], r.title)), True
    return None, reached_all


def _is_same_work(fields: dict[str, Any], record: SourceRecord) -> bool:
    """Aynı başlık yetmez: "Editorial" gibi başlıklar yinelenir."""
    if _title_score(fields["title"], record.title) < SAME_TITLE:
        return False
    families = family_names(fields)
    same_author = bool(families) and any(_same_name(families[0], f) for f in record.families)
    year = year_of(fields)
    same_year = year is not None and any(abs(year - y) <= 1 for y in record.years)
    return same_author or (same_year and (not families or not record.families))


def _title_score(cited: str, found: str) -> float:
    a, b = fold(cited), fold(found)
    if not a or not b:
        return 0
    # Alt başlık kaynaklarda bazen yazılmaz.
    short, long = sorted((a, b), key=len)
    if len(short.split()) >= 4 and long.startswith(short + " "):
        return 100
    return fuzz.ratio(a, b)


def _same_name(a: str, b: str) -> bool:
    a, b = fold(a), fold(b)
    return a == b or fuzz.ratio(a, b) >= 85 or (len(b) > 3 and (a in b.split() or b in a.split()))


def _compare(fields: dict[str, Any], record: SourceRecord) -> Verification:
    differences: list[dict[str, str]] = []
    additions: list[dict[str, str]] = []

    def differs(name: str, document: Any, source: Any) -> None:
        label = {**FIELD_LABELS, "issue": "sayı", "DOI": "DOI"}[name]
        differences.append(
            {"field": name, "label": label, "document": str(document), "source": str(source)}
        )

    title = fields.get("title", "")
    score = _title_score(title, record.title) if title and record.title else 100
    if score < SAME_TITLE:
        differs("title", title, record.title)

    families = family_names(fields)
    if families and record.families:
        unknown = [f for f in families if not any(_same_name(f, r) for r in record.families)]
        incomplete = len(families) < len(record.families) and not fields.get("authors-shortened")
        if unknown or incomplete:
            differs("author", ", ".join(families), _names(record.families))

    year = year_of(fields)
    if year and record.years and year not in record.years:
        differs("issued", year, " / ".join(map(str, record.years)))

    container = fields.get("container-title")
    if container and record.containers:
        if not any(_same_container(container, name) for name in record.containers):
            differs("container-title", container, record.containers[0])

    pages = record.page or record.number
    cited_pages = fields.get("page") or fields.get("number")
    if cited_pages and pages:
        known = [value for value in (record.page, record.number) if value]
        if not any(_first_page(cited_pages) == _first_page(value) for value in known):
            differs("page", cited_pages, pages)
    for name, found in (("volume", record.volume), ("issue", record.issue)):
        if fields.get(name) and found and fold(fields[name]) != fold(found):
            differs(name, fields[name], found)

    cited_doi = fields.get("DOI")
    if cited_doi and record.doi and cited_doi.lower() != record.doi.lower():
        differs("DOI", cited_doi, record.doi)

    is_article = fields.get("type") == "article-journal"
    for name, label, present, found in (
        ("issued", "yıl", year or fields.get("no_date"), record.years and record.years[0]),
        ("volume", "cilt", fields.get("volume") or not is_article, record.volume),
        ("issue", "sayı", fields.get("issue") or not is_article, record.issue),
        ("page", "sayfa veya makale numarası", cited_pages or not is_article, pages),
        ("DOI", "DOI", cited_doi, record.doi),
    ):
        if not present and found:
            additions.append({"field": name, "label": label, "source": str(found)})

    if score < OTHER_WORK:
        note = "Bu DOI başka bir yayına ait görünüyor."
    elif differences:
        note = f"Yayın {record.source} üzerinde bulundu ama bazı bilgiler farklı."
    else:
        note = f"Künye {record.source} kaydıyla uyuşuyor."
    return Verification(
        VerificationStatus.MISMATCH if differences else VerificationStatus.VERIFIED,
        note,
        record,
        differences,
        additions,
    )


def _names(families: list[str]) -> str:
    return ", ".join(families[:8]) + (f" ve {len(families) - 8} kişi daha" if families[8:] else "")


def _first_page(value: str) -> str:
    return re.split(r"[-–—]", value)[0].strip().lower()


def _same_container(cited: str, found: str) -> bool:
    ignored = {"the", "of", "and", "for", "in", "on", "ve", "a", "an"}
    a = [word for word in fold(cited).split() if word not in ignored]
    b = [word for word in fold(found).split() if word not in ignored]
    if fuzz.ratio(" ".join(a), " ".join(b)) >= 88:
        return True
    # Kısaltma: "Int. J. Educ. Integr." ve "International Journal for Educational Integrity"
    short, long = sorted((a, b), key=lambda words: len("".join(words)))
    return (
        len(short) == len(long)
        and bool(short)
        and all(y.startswith(x) for x, y in zip(short, long, strict=True))
    )
