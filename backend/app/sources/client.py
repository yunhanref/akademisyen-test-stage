"""Crossref, OpenAlex ve doi.org sorguları.

Bulunamayan kayıt `None` döner. Ağ hatası, zaman aşımı ve istek sınırı `SourceUnavailable`
yükseltir; ikisi karıştırılırsa internet kesintisi "kaynak yok" gibi görünür.
"""

import time
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

import httpx

from .records import SourceRecord, from_crossref, from_openalex

CROSSREF = "https://api.crossref.org/works"
OPENALEX = "https://api.openalex.org/works"
DOI_HANDLES = "https://doi.org/api/handles"

# Kimliksiz erişimde Crossref'in sınırı: DOI 5/sn, arama 1/sn
_INTERVALS = {"crossref": 0.25, "crossref-search": 1.1, "openalex": 0.25, "doi.org": 0.1}
_ATTEMPTS = 3
_MAX_WAIT = 8.0


class SourceUnavailable(Exception):
    """Kaynağa ulaşılamadı; sonuç bilinmiyor."""


class SourceClient:
    def __init__(
        self,
        mailto: str = "",
        openalex_key: str = "",
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        # İletişim adresi yalnızca kullanıcı ayarladıysa gönderilir.
        agent = "AkademikDenetim/0.1" + (f" (mailto:{mailto})" if mailto else "")
        self._http = httpx.Client(
            timeout=httpx.Timeout(12, connect=5), headers={"User-Agent": agent}, transport=transport
        )
        self._openalex_key = openalex_key
        self._sleep = sleep
        self._last: dict[str, float] = {}
        self._failures: dict[str, int] = {}
        # Yalnızca bellekte; belge silinince künyeleri diskte kalmaz.
        self._cache: dict[str, Any] = {}

    def __enter__(self) -> "SourceClient":
        return self

    def __exit__(self, *_: object) -> None:
        self._http.close()

    def crossref_by_doi(self, doi: str) -> SourceRecord | None:
        body = self._get("crossref", f"{CROSSREF}/{quote(doi, safe='')}")
        return from_crossref(body["message"]) if body else None

    def crossref_search(self, query: str) -> list[SourceRecord]:
        body = self._get(
            "crossref-search", CROSSREF, {"query.bibliographic": query[:400], "rows": "5"}
        )
        return [from_crossref(item) for item in body["message"]["items"]] if body else []

    def openalex_by_doi(self, doi: str) -> SourceRecord | None:
        body = self._get("openalex", f"{OPENALEX}/doi:{quote(doi, safe='/')}", self._key())
        return from_openalex(body) if body else None

    def openalex_search(self, title: str) -> list[SourceRecord]:
        # Virgül ve dikey çizgi süzgeç sözdiziminde ayraçtır.
        words = " ".join(title.replace(",", " ").replace("|", " ").replace(":", " ").split())
        body = self._get(
            "openalex",
            OPENALEX,
            {"filter": f"title.search:{words[:300]}", "per-page": "5", **self._key()},
        )
        return [from_openalex(item) for item in body["results"]] if body else []

    def doi_exists(self, doi: str) -> bool:
        """DOI herhangi bir kurumda kayıtlı mı? Crossref bütün DOI'leri içermez."""
        body = self._get("doi.org", f"{DOI_HANDLES}/{quote(doi, safe='/')}")
        return bool(body) and body.get("responseCode") == 1

    def _key(self) -> dict[str, str]:
        return {"api_key": self._openalex_key} if self._openalex_key else {}

    def _get(self, source: str, url: str, params: dict[str, str] | None = None) -> Any:
        cache_key = str(httpx.URL(url, params=params or {}))
        if cache_key in self._cache:
            return self._cache[cache_key]
        if self._failures.get(source, 0) >= 2:
            # İnternet yokken yüz kaynak için ayrı ayrı beklenmez.
            raise SourceUnavailable(source)
        body = self._request(source, url, params)
        self._cache[cache_key] = body
        return body

    def _request(self, source: str, url: str, params: dict[str, str] | None) -> Any:
        for attempt in range(_ATTEMPTS):
            wait = self._last.get(source, 0) + _INTERVALS[source] - time.monotonic()
            if wait > 0:
                self._sleep(wait)
            self._last[source] = time.monotonic()
            delay = float(2**attempt)
            try:
                response = self._http.get(url, params=params)
                if response.status_code == 404:
                    self._failures[source] = 0
                    return None
                if response.status_code == 200:
                    body = response.json()
                    self._failures[source] = 0
                    return body
                if response.status_code != 429 and response.status_code < 500:
                    break
                retry_after = response.headers.get("Retry-After", "")
                delay = float(retry_after) if retry_after.isdigit() else delay
            except (httpx.HTTPError, ValueError):
                pass
            if attempt < _ATTEMPTS - 1:
                self._sleep(min(delay, _MAX_WAIT))
        self._failures[source] = self._failures.get(source, 0) + 1
        raise SourceUnavailable(source)
