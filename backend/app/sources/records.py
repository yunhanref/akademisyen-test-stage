"""Farklı kaynakların yanıtlarını tek yapıya çevirir."""

import re
from dataclasses import dataclass, field
from typing import Any


@dataclass
class SourceRecord:
    source: str
    title: str = ""
    families: list[str] = field(default_factory=list)
    # Çevrimiçi ve basılı yayın yılı farklı olabilir; ikisi de geçerlidir.
    years: list[int] = field(default_factory=list)
    containers: list[str] = field(default_factory=list)
    volume: str | None = None
    issue: str | None = None
    page: str | None = None
    number: str | None = None
    doi: str | None = None
    retracted: bool = False
    # Geri çekme duyurusunun DOI'si
    retraction_notice: str | None = None


def _plain(text: str) -> str:
    return " ".join(re.sub(r"</?[a-zA-Z][^>]*>", "", text).split())


def from_crossref(item: dict[str, Any]) -> SourceRecord:
    dates = [item.get(k) for k in ("published-print", "published-online", "issued", "published")]
    years = {d["date-parts"][0][0] for d in dates if d and d.get("date-parts", [[None]])[0]}
    # Düzeltme (correction) geri çekme değildir.
    notice = next((u for u in item.get("updated-by", []) if u.get("type") == "retraction"), None)
    title = _plain(" ".join(item.get("title") or [])[:1000])
    subtitle = _plain(" ".join(item.get("subtitle") or [])[:500])
    if subtitle and subtitle.lower() not in title.lower():
        title = f"{title}: {subtitle}"
    return SourceRecord(
        source="Crossref",
        title=re.sub(r"^RETRACTED(?: ARTICLE)?\s*:\s*", "", title, flags=re.I),
        families=[a.get("family") or a.get("name", "") for a in item.get("author", [])],
        years=sorted(year for year in years if year),
        containers=[
            _plain(name)
            for key in ("container-title", "short-container-title")
            for name in item.get(key) or []
        ],
        volume=item.get("volume"),
        issue=item.get("issue"),
        page=item.get("page"),
        number=item.get("article-number"),
        doi=item.get("DOI"),
        retracted=notice is not None,
        retraction_notice=notice.get("DOI") if notice else None,
    )


def from_openalex(item: dict[str, Any]) -> SourceRecord:
    biblio = item.get("biblio") or {}
    location = (item.get("primary_location") or {}).get("source") or {}
    first, last = biblio.get("first_page"), biblio.get("last_page")
    names = [
        a.get("raw_author_name") or (a.get("author") or {}).get("display_name") or ""
        for a in item.get("authorships", [])
    ]
    return SourceRecord(
        source="OpenAlex",
        title=re.sub(
            r"^RETRACTED(?: ARTICLE)?\s*:\s*", "", _plain(item.get("title") or ""), flags=re.I
        ),
        # OpenAlex ad ve soyadı ayırmaz.
        families=[
            name.split(",")[0] if "," in name else name.split()[-1] for name in names if name
        ],
        years=[item["publication_year"]] if item.get("publication_year") else [],
        containers=[location["display_name"]] if location.get("display_name") else [],
        volume=biblio.get("volume"),
        issue=biblio.get("issue"),
        page=f"{first}-{last}" if first and last and first != last else first,
        doi=(item.get("doi") or "").removeprefix("https://doi.org/") or None,
        retracted=bool(item.get("is_retracted")),
    )
