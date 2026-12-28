"""OpenAlex kayıtlarını yayına çevirir, tekrarları birleştirir ve sıralar.

Yayın yalnızca veri kaynağından gelir; yapay zekâ yayın ekleyemez ve sırayı değiştiremez.
"""

import re
from dataclasses import dataclass, field
from typing import Any

from ..documents.headings import fold

# Sonucun hangi aramada bulunduğu; kullanıcıya gösterilir.
TURKISH, ENGLISH, TOPIC = "Türkçe sözcükler", "İngilizce sözcükler", "konu cümlesi"

# Sıra birleştirmede (reciprocal rank fusion) yaygın kullanılan sabit
_RANK_CONSTANT = 60


@dataclass
class Publication:
    id: str
    title: str
    authors: list[str]
    year: int | None
    venue: str | None
    type: str
    language: str | None
    citations: int
    doi: str | None
    url: str
    pdf_url: str | None
    open_access: bool
    reference_count: int
    abstract: str
    retracted: bool
    # Bulunduğu aramalar ve o aramadaki sırası
    ranks: dict[str, int] = field(default_factory=dict)
    # Başlıkta geçen arama sözcükleri
    title_words: list[str] = field(default_factory=list)


def from_work(item: dict[str, Any]) -> Publication | None:
    """Başlığı olmayan kayıt listelenemez."""
    title = _plain(item.get("title") or "")
    if not title:
        return None
    place = item.get("primary_location") or {}
    best = item.get("best_oa_location") or {}
    doi = (item.get("doi") or "").removeprefix("https://doi.org/") or None
    names = [
        (a.get("author") or {}).get("display_name") or a.get("raw_author_name") or ""
        for a in item.get("authorships") or []
    ]
    return Publication(
        id=item["id"].rsplit("/", 1)[-1],
        title=title,
        authors=[name for name in names if name],
        year=item.get("publication_year"),
        venue=(place.get("source") or {}).get("display_name"),
        type=item.get("type") or "other",
        language=item.get("language"),
        citations=item.get("cited_by_count") or 0,
        doi=doi,
        url=(f"https://doi.org/{doi}" if doi else _link(place.get("landing_page_url")))
        or item["id"],
        pdf_url=_link(best.get("pdf_url")),
        open_access=bool((item.get("open_access") or {}).get("is_oa")),
        reference_count=len(item.get("referenced_works") or []),
        abstract=_abstract(item.get("abstract_inverted_index")),
        retracted=bool(item.get("is_retracted")),
    )


def clean_query(text: str) -> str:
    """Arama dilinin özel işaretlerini çıkarır; tırnaklı söz öbeği korunur."""
    text = re.sub(r"[^\w\s\"'’-]", " ", text.replace("“", '"').replace("”", '"'))
    if text.count('"') % 2:
        text = text.replace('"', " ")
    return " ".join(text.split())


def merge(results: dict[str, list[Publication]], queries: list[str]) -> list[Publication]:
    """Aramaları tek listede birleştirir, tekrarları ayıklar ve ilgiye göre sıralar."""
    kept: list[Publication] = []
    by_doi: dict[str, Publication] = {}
    by_title: dict[str, list[Publication]] = {}
    for name, publications in results.items():
        for rank, item in enumerate(publications, 1):
            title = " ".join(re.findall(r"\w+", fold(item.title)))
            doi = (item.doi or "").lower()
            same = by_doi.get(doi) if doi else None
            same = same or next((p for p in by_title.get(title, []) if _same_work(p, item)), None)
            if same is None:
                same = item
                kept.append(item)
                by_title.setdefault(title, []).append(item)
            elif _quality(item) > _quality(same):
                # Özeti olan veya çok atıf alan kayıt gösterilir; yeri ve sıraları korunur.
                item.ranks = same.ranks
                same.__dict__.update(item.__dict__)
            if doi:
                by_doi[doi] = same
            same.ranks.setdefault(name, rank)
    words = [_stems(query) for query in queries]
    for item in kept:
        item.title_words = max((_found(item.title, group) for group in words), key=len, default=[])
    return sorted(kept, key=lambda item: -_score(item, words))


def _score(item: Publication, words: list[dict[str, str]]) -> float:
    """Aramalardaki sırası ve başlığın arama sözcüklerini karşılama oranı."""
    # Cümleyle arama denemelerde daha zayıf sonuç verdi; ağırlığı yarıdır.
    ranks = sum(
        (0.5 if name == TOPIC else 1) / (_RANK_CONSTANT + rank) for name, rank in item.ranks.items()
    )
    share = max((len(_found(item.title, g)) / len(g) for g in words if g), default=0)
    return ranks * (1 + share)


def _stems(query: str) -> dict[str, str]:
    """Kısaltılmış sözcük → sözcük. Türkçe ekler ("başarı", "başarısına") eşleşsin."""
    return {
        fold(word)[:5]: word
        for word in re.findall(r"\w+", query)
        if len(word) > 2 or word.isupper()
    }


def _found(title: str, stems: dict[str, str]) -> list[str]:
    title_words = re.findall(r"\w+", fold(title))
    return [
        word for stem, word in stems.items() if any(other.startswith(stem) for other in title_words)
    ]


def _same_work(one: Publication, other: Publication) -> bool:
    """Aynı başlık yetmez: "Editörden" gibi başlıklar farklı yayınlarda da bulunur."""
    if one.year and other.year and abs(one.year - other.year) > 1:
        return False
    if not one.authors or not other.authors:
        return len(one.title.split()) >= 5
    return fold(one.authors[0]).split()[-1:] == fold(other.authors[0]).split()[-1:]


def _quality(item: Publication) -> tuple[bool, int]:
    return bool(item.abstract), item.citations


def _abstract(index: dict[str, list[int]] | None) -> str:
    """OpenAlex özeti sözcüklerin konumlarıyla verir."""
    places = sorted((place, word) for word, found in (index or {}).items() for place in found)
    return _plain(" ".join(word for _, word in places))


def _plain(text: str) -> str:
    return " ".join(re.sub(r"</?[a-zA-Z][^>]*>", "", text).split())


def _link(url: str | None) -> str | None:
    """Kaynaktan gelen adres yalnızca web bağlantısıysa kullanılır."""
    return url if url and re.match(r"https?://", url) else None
