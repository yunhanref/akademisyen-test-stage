"""Bilgi doğrulama. Testler internete çıkmaz; OpenAlex ve Gemini'nin yanıtı taklit edilir."""

import json

import httpx
import pytest
from sqlalchemy import func, select
from test_ai import KEY, gemini  # noqa: F401
from test_literature import work
from test_rules import make_docx, upload

from app.models import AiAnswer
from app.sources import SourceClient

ABSTRACT = "Uyku süresi arttıkça not ortalaması yükseldi. Etki yalnızca birinci sınıflarda görüldü."
CLAIM = "Uyku her öğrencinin başarısını artırır (Kaya, 2020)."
BOOK = "Okuma alışkanlığı ailede başlar."
UNCITED = "Öğrencilerin çoğu geceleri beş saatten az uyur."


def paper(document) -> None:
    document.add_paragraph("Uyku ve Başarı Üzerine Bir İnceleme", style="Title")
    document.add_paragraph("Gizli Yazar")
    document.add_heading("ÖZET", 1)
    document.add_paragraph("Bu özette kaynak gerekmez.")
    document.add_heading("1. GİRİŞ", 1)
    document.add_paragraph(f"{CLAIM} {UNCITED}")
    document.add_heading("1.1. Önceki çalışmalar", 2)
    # Atıf noktadan sonra yazılmış
    document.add_paragraph(f"{BOOK} (Demir, 2015). Kaynakçada olmayan bir atıf (Ak, 1999).")
    document.add_heading("TEŞEKKÜR", 1)
    document.add_paragraph("Aileme teşekkür ederim.")
    document.add_heading("KAYNAKÇA", 1)
    document.add_paragraph(
        "Demir, B. (2015). Okuma alışkanlığı ve aile. Eğitim Dergisi, 3(1), 1-9."
    )
    document.add_paragraph(
        "Kaya, A. (2020). Uyku ve başarı. Eğitim Dergisi, 5(2), 10-20. https://doi.org/10.1000/a"
    )


@pytest.fixture
def openalex(client):
    """`works`: DOI'ye göre kayıt, `titles`: başlık aramasının sonucu, `down`: ulaşılamıyor"""

    class Fake:
        requests: list[httpx.Request]
        works: dict
        titles: list
        down = False

    fake = Fake()
    fake.requests, fake.titles = [], []
    fake.works = {"10.1000/a": work(1, "Uyku ve başarı", ABSTRACT, doi="https://doi.org/10.1000/a")}

    def handle(request: httpx.Request) -> httpx.Response:
        fake.requests.append(request)
        if fake.down:
            return httpx.Response(503)
        if "/doi:" in request.url.path:
            found = fake.works.get(request.url.path.split("/doi:")[1])
            return httpx.Response(200, json=found) if found else httpx.Response(404)
        return httpx.Response(200, json={"results": fake.titles})

    client.app.state.make_source_client = lambda: SourceClient(
        transport=httpx.MockTransport(handle), sleep=lambda _: None
    )
    return fake


@pytest.fixture
def url(client):
    return f"/api/documents/{upload(client, make_docx(paper))}/claims"


def answers(verdict="partial", quote="yalnızca birinci sınıflarda", uncited=(UNCITED,)):
    """Sahte Gemini: karşılaştırma ve atıfsız iddia isteklerini ayırır."""

    def answer(request: httpx.Request) -> httpx.Response:
        text = json.loads(request.content)["input"]
        if "<eslesme" in text:
            items = [
                {"number": n, "verdict": verdict, "reason": "Gerekçe.", "quote": quote}
                for n in range(1, text.count("<eslesme") + 1)
            ]
        else:
            items = [{"quote": q, "reason": "Dayanağı yazılmamış."} for q in uncited]
        part = {"type": "text", "text": json.dumps({"items": items})}
        step = {"type": "model_output", "content": [part]}
        return httpx.Response(200, json={"status": "completed", "steps": [step]})

    return answer


def requests_of(client, url: str) -> dict[str, dict]:
    return {item["kind"]: item for item in client.get(f"{url}/requests").json()["items"]}


def send(client, url: str, item: dict) -> httpx.Response:
    return client.post(
        f"{url}/requests", json={key: item[key] for key in ("kind", "marks", "fingerprint")}
    )


def run(client, url: str) -> dict:
    client.post(f"{url}/abstracts")
    for item in requests_of(client, url).values():
        response = send(client, url, item)
        assert response.status_code == 200, response.text
    return client.get(url).json()


def test_cited_sentences_are_paired_with_their_sources(client, openalex, url):
    view = client.get(url).json()
    text = client.get(url.removesuffix("/claims")).json()["text"]
    assert [text[p["start"] : p["end"]] for p in view["pairs"]] == [
        CLAIM,
        # Atıf ayrı cümle gibi durduğunda iddia önceki cümleden alınır.
        f"{BOOK} (Demir, 2015).",
    ]
    assert {p["status"] for p in view["pairs"]} == {"waiting"}
    assert (view["cited_sentences"], view["unmatched"], view["searched"]) == (2, 1, 0)
    assert openalex.requests == []


def test_only_doi_or_title_goes_to_openalex(client, openalex, gemini, url):  # noqa: F811
    view = client.post(f"{url}/abstracts").json()
    sent = " ".join(str(r.url.copy_with(query=None)) + str(r.url.params) for r in openalex.requests)
    assert "10.1000/a" in sent and "Okuma" in sent
    assert "Gizli" not in sent and "artırır" not in sent
    assert gemini.requests == []
    found, missing = view["pairs"]
    assert (found["status"], missing["status"]) == ("waiting", "not_assessable")
    assert "bulunamadı" in missing["reason"] and "yanlış olduğunu göstermez" in missing["reason"]
    # Alınan özet saklanır, yeniden sorulmaz.
    before = len(openalex.requests)
    client.post(f"{url}/abstracts")
    assert len(openalex.requests) == before


def test_unreachable_source_is_not_called_missing(client, openalex, url):
    openalex.down = True
    view = client.post(f"{url}/abstracts").json()
    assert {p["status"] for p in view["pairs"]} == {"unchecked"}
    assert client.get(f"{url}/requests").json()["unchecked"] == 2
    openalex.down = False
    assert client.post(f"{url}/abstracts").json()["pairs"][0]["status"] == "waiting"


def test_abstract_of_another_work_is_not_used(client, openalex, url):
    openalex.works["10.1000/a"] = work(5, "Bambaşka bir yayın", ABSTRACT)
    assert client.post(f"{url}/abstracts").json()["pairs"][0]["status"] == "not_assessable"


def test_work_without_doi_is_found_by_title(client, openalex, url):
    names = [{"author": {"display_name": "Banu Demir"}}]
    title = "Okuma alışkanlığı ve aile"
    openalex.titles = [
        work(7, title, ABSTRACT, publication_year=2015),
        work(8, title, "Aile etkilidir.", publication_year=2015, authorships=names),
    ]
    client.post(f"{url}/abstracts")
    assert "Aile etkilidir." in requests_of(client, url)["compare"]["text"]


def test_nothing_is_sent_before_approval(client, openalex, gemini, url):  # noqa: F811
    client.post(f"{url}/abstracts")
    items = requests_of(client, url)
    assert client.get(f"{url}/requests").json()["without_abstract"] == 1
    for item in items.values():
        assert send(client, url, {**item, "fingerprint": "eski"}).status_code == 409
        assert send(client, url, {**item, "marks": ["yok"]}).status_code == 409
    assert gemini.requests == []
    gemini.answer = answers()
    for item in items.values():
        send(client, url, item)
    for item, request in zip(items.values(), gemini.requests, strict=True):
        assert item["text"] in json.loads(request.content)["input"]
        # Kapak, özet, teşekkür ve kaynakça gitmez.
        for other in ("Gizli", "kaynak gerekmez", "teşekkür", "Dergisi", KEY):
            assert other not in request.content.decode() + json.loads(request.content)["input"]


def test_results_show_the_evidence(client, openalex, gemini, url):  # noqa: F811
    gemini.answer = answers()
    view = run(client, url)
    pair = view["pairs"][0]
    assert (pair["status"], pair["quote"]) == ("partial", "yalnızca birinci sınıflarda")
    text = client.get(url.removesuffix("/claims")).json()["text"]
    assert [text[u["start"] : u["end"]] for u in view["uncited"]] == [UNCITED]
    assert view["searched"] == view["chunks"] == 1
    # Aynı metin yeniden gönderilmez.
    assert requests_of(client, url) == {}


@pytest.mark.parametrize("quote", ["", "Bu söz özette geçmiyor"])
@pytest.mark.parametrize("verdict", ["supported", "contradicts"])
def test_result_without_evidence_is_not_shown(client, openalex, gemini, url, verdict, quote):  # noqa: F811
    gemini.answer = answers(verdict, quote)
    pair = run(client, url)["pairs"][0]
    assert (pair["status"], pair["quote"]) == ("not_assessable", "")
    assert "dayanak özette bulunamadığı" in pair["reason"]


def test_cited_or_invented_sentences_are_not_called_uncited(client, openalex, gemini, url):  # noqa: F811
    gemini.answer = answers(uncited=(CLAIM, BOOK, "Metinde olmayan bir cümle budur.", "uyur"))
    assert run(client, url)["uncited"] == []


def test_failed_request_keeps_earlier_answers(client, openalex, gemini, url, session):  # noqa: F811
    client.post(f"{url}/abstracts")
    items = requests_of(client, url)
    gemini.answer = answers()
    assert send(client, url, items["compare"]).status_code == 200
    gemini.answer = lambda _: httpx.Response(429)
    failed = send(client, url, items["uncited"])
    assert failed.status_code == 502 and "sınırı" in failed.json()["detail"]
    assert list(requests_of(client, url)) == ["uncited"]
    client.delete(url.removesuffix("/claims"))
    assert session.scalar(select(func.count(AiAnswer.id))) == 0


def test_missing_answer_stays_waiting(client, openalex, gemini, url):  # noqa: F811
    openalex.titles = [
        work(
            8,
            "Okuma alışkanlığı ve aile",
            "Aile etkilidir.",
            publication_year=2015,
            authorships=[{"author": {"display_name": "Banu Demir"}}],
        )
    ]
    client.post(f"{url}/abstracts")
    item = requests_of(client, url)["compare"]
    assert item["pairs"] == 2

    def only_second(request: httpx.Request) -> httpx.Response:
        body = json.loads(answers("supported", "Aile etkilidir.")(request).content)
        part = body["steps"][0]["content"][0]
        part["text"] = json.dumps({"items": json.loads(part["text"])["items"][1:]})
        return httpx.Response(200, json=body)

    gemini.answer = only_second
    view = send(client, url, item).json()
    assert [p["status"] for p in view["pairs"]] == ["waiting", "supported"]
    assert requests_of(client, url)["compare"]["pairs"] == 1
