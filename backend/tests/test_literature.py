"""Literatür tarama. Testler internete çıkmaz; OpenAlex ve Gemini'nin yanıtı taklit edilir."""

import json

import httpx
import pytest
from sqlalchemy import func, select
from test_ai import KEY, gemini  # noqa: F401

from app.literature.publications import clean_query
from app.models import LiteratureAnswer
from app.sources import SourceClient

TOPIC = "Uyku süresinin akademik başarıya etkisi"
SEARCH = {"topic": TOPIC, "turkish": "uyku akademik başarı", "english": "sleep academic success"}


def work(number: int, title: str, abstract: str = "", **values) -> dict:
    index: dict[str, list[int]] = {}
    for place, word in enumerate(abstract.split()):
        index.setdefault(word, []).append(place)
    return {
        "id": f"https://openalex.org/W{number}",
        "title": title,
        "publication_year": 2020,
        "language": "tr",
        "type": "article",
        "cited_by_count": 1,
        "authorships": [{"author": {"display_name": "Ayşe Kaya"}}],
        "abstract_inverted_index": index or None,
        "referenced_works": [],
        **values,
    }


@pytest.fixture
def openalex(client):
    """Arama türüne göre yanıt verir. Değeri sayı olan arama o hata kodunu döndürür."""

    class Fake:
        requests: list[httpx.Request] = []
        answers: dict = {}

    fake = Fake()
    fake.requests, fake.answers = [], {}

    def handle(request: httpx.Request) -> httpx.Response:
        fake.requests.append(request)
        params = request.url.params
        key = next((params[k] for k in ("search", "search.semantic") if k in params), None)
        answer = fake.answers.get(key or params["filter"], [])
        if isinstance(answer, int):
            return httpx.Response(answer)
        return httpx.Response(200, json={"results": answer})

    client.app.state.make_source_client = lambda: SourceClient(
        transport=httpx.MockTransport(handle), sleep=lambda _: None
    )
    return fake


def run(client, **values) -> dict:
    response = client.post("/api/literature/search", json={**SEARCH, **values})
    assert response.status_code == 200, response.text
    return response.json()


def test_results_are_merged_and_ranked_with_a_reason(client, openalex):
    first = work(1, "Uyku ve akademik başarı", doi="https://doi.org/10.1/A")
    openalex.answers = {
        SEARCH["turkish"]: [work(9, "Başka bir konu"), first],
        # Aynı DOI ve özeti olan kayıt gösterilir.
        SEARCH["english"]: [
            work(2, "Uyku ve akademik başarı", "Özet.", doi="https://doi.org/10.1/a")
        ],
    }
    result = run(client)
    top, other = result["publications"]
    assert (top["id"], top["has_abstract"], result["merged"]) == ("W2", True, 1)
    assert top["found_by"] == ["Türkçe sözcükler", "İngilizce sözcükler"]
    assert top["title_words"] == ["uyku", "akademik", "başarı"]
    assert (other["id"], other["title_words"]) == ("W9", [])
    assert "abstract" not in top


@pytest.mark.parametrize(
    ("values", "count"),
    [
        ({"publication_year": 2021}, 1),
        ({"publication_year": 2010}, 2),
        ({"authorships": [{"author": {"display_name": "Ali Demir"}}]}, 2),
    ],
)
def test_same_title_is_merged_only_for_the_same_work(client, openalex, values, count):
    openalex.answers = {
        SEARCH["turkish"]: [work(1, "Editörden"), work(2, "EDİTÖRDEN", **values)],
    }
    assert len(run(client)["publications"]) == count


def test_one_failed_search_does_not_hide_the_others(client, openalex):
    openalex.answers = {SEARCH["turkish"]: [work(1, "Uyku")], TOPIC: 429}
    result = run(client)
    assert (len(result["publications"]), result["failed"]) == (1, ["konu cümlesi"])
    # Cümleyle arama ek sonuçtur, reddedilince yeniden denenmez.
    assert sum("search.semantic" in r.url.params for r in openalex.requests) == 1

    openalex.answers = dict.fromkeys(SEARCH.values(), 503)
    response = client.post("/api/literature/search", json=SEARCH)
    assert response.status_code == 502 and "OpenAlex" in response.json()["detail"]


def test_year_limit_applies_to_every_search(client, openalex):
    old = work(1, "Eski", publication_year=2001)
    openalex.answers = {TOPIC: [old, work(2, "Yeni", publication_year=2025)]}
    assert [p["id"] for p in run(client, since=2024)["publications"]] == ["W2"]
    filters = {r.url.params.get("filter") for r in openalex.requests if "search" in r.url.params}
    assert filters == {"from_publication_date:2024-01-01"}


def test_search_needs_words(client, openalex):
    data = {"topic": TOPIC, "turkish": " ? ", "english": ""}
    assert client.post("/api/literature/search", json=data).status_code == 422
    assert openalex.requests == []


def test_query_operators_are_removed():
    assert clean_query("uyku* | (başarı), ~öğrenci?") == "uyku başarı öğrenci"
    assert clean_query('"uyku süresi" COVID-19') == '"uyku süresi" COVID-19'
    assert clean_query('"uyku süresi') == "uyku süresi"


def test_unsafe_links_are_not_shown(client, openalex):
    place = {"landing_page_url": "javascript:alert(1)", "pdf_url": "javascript:alert(1)"}
    item = work(1, "Uyku", primary_location=place, best_oa_location=place)
    openalex.answers = {SEARCH["turkish"]: [item]}
    [shown] = run(client)["publications"]
    assert (shown["url"], shown["pdf_url"]) == ("https://openalex.org/W1", None)


def test_references_of_a_publication(client, openalex):
    openalex.answers = {
        "openalex:W1": [work(1, "Uyku", referenced_works=["https://openalex.org/W5"] * 2)],
        "openalex:W5|W5": [work(5, "Kaynak")],
        "openalex:W2": [work(2, "Kaynakçasız")],
    }
    shown = client.get("/api/literature/works/W1/references").json()
    assert (shown["total"], shown["publications"][0]["title"]) == (2, "Kaynak")
    assert client.get("/api/literature/works/W2/references").json()["total"] == 0
    assert client.get("/api/literature/works/x|y/references").status_code == 422


def reply(answer: dict) -> httpx.Response:
    step = {"type": "model_output", "content": [{"type": "text", "text": json.dumps(answer)}]}
    return httpx.Response(200, json={"status": "completed", "steps": [step]})


def approve(client, path: str, data: dict) -> httpx.Response:
    preview = client.post(f"/api/literature/{path}/preview", json=data).json()
    body = {**data, "fingerprint": preview["fingerprint"]}
    return client.post(f"/api/literature/{path}", json=body)


def test_topic_is_sent_only_after_approval(client, gemini, session):  # noqa: F811
    data = {"topic": TOPIC}
    preview = client.post("/api/literature/queries/preview", json=data).json()
    assert preview["text"] == TOPIC and KEY not in json.dumps(preview)
    wrong = {**data, "fingerprint": "eski"}
    assert client.post("/api/literature/queries", json=wrong).status_code == 409
    assert client.post("/api/literature/queries", json=data).status_code == 422
    assert gemini.requests == []

    gemini.answer = lambda _: reply({"turkish": "uyku, başarı", "english": "sleep (success)"})
    for _ in range(2):
        answer = approve(client, "queries", data).json()
        assert answer == {"turkish": "uyku başarı", "english": "sleep success"}
    # Aynı konu ikinci kez gönderilmez.
    assert len(gemini.requests) == 1
    assert session.scalar(select(func.count()).select_from(LiteratureAnswer)) == 1


ABSTRACT = "Bu çalışma uykuyu inceler. Ankete 1,234 öğrenci katıldı. Uyku azaldıkça başarı düştü."


def cell(text: str = "", quote: str = "") -> dict:
    return {"text": text, "quote": quote}


def test_comparison_cells_are_checked_against_the_abstract(client, gemini, openalex):  # noqa: F811
    openalex.answers = {
        "openalex:W2|W1": [work(1, "Birinci", ABSTRACT), work(2, "İkinci", "Kısa özet.")]
    }
    row = {
        "number": 2,
        "purpose": cell("Uykuyu incelemek", "Bu çalışma uykuyu inceler."),
        "method": cell(),
        "sample": cell("1.234 öğrenci", "Ankete 1,234 öğrenci katıldı."),
        "finding": cell("Başarı %40 düştü", "Uyku azaldıkça başarı düştü."),
    }
    gemini.answer = lambda _: reply({"rows": [row, {**row, "number": 7}]})
    response = approve(client, "comparison", {"ids": ["W2", "W1"]})
    assert response.status_code == 200, response.text
    second, first = response.json()
    # Yanıtta olmayan yayın boş döner, uydurulan satır alınmaz.
    assert (second["id"], second["cells"]) == ("W2", None)
    cells = first["cells"]
    assert cells["purpose"]["supported"] and cells["sample"]["supported"]
    assert cells["method"] == {"text": "", "quote": "", "supported": True}
    # Özette olmayan sayı
    assert not cells["finding"]["supported"]


def test_quote_from_another_abstract_is_not_shown(client, gemini, openalex):  # noqa: F811
    openalex.answers = {
        "openalex:W1|W2": [work(1, "Birinci", ABSTRACT), work(2, "İkinci", "Kısa özet.")]
    }
    wrong = cell("Uykuyu incelemek", "Bu çalışma uykuyu inceler.")
    row = {"number": 2, **dict.fromkeys(("purpose", "method", "sample", "finding"), wrong)}
    gemini.answer = lambda _: reply({"rows": [row]})
    shown = approve(client, "comparison", {"ids": ["W1", "W2"]}).json()[1]["cells"]["purpose"]
    assert shown == {"text": "Uykuyu incelemek", "quote": "", "supported": False}


def test_publications_without_abstract_cannot_be_compared(client, gemini, openalex):  # noqa: F811
    openalex.answers = {"openalex:W1|W2": [work(1, "Birinci", ABSTRACT), work(2, "İkinci")]}
    for ids, status in ((["W1", "W2"], 422), (["W1"], 422), (["W1", "W1"], 422)):
        response = client.post("/api/literature/comparison/preview", json={"ids": ids})
        assert response.status_code == status
    assert gemini.requests == []
