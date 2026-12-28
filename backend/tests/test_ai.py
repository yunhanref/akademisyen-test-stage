"""Yapay zekâ istekleri. Testler internete çıkmaz; Gemini'nin yanıtı taklit edilir."""

import json

import httpx
import pytest
from sqlalchemy import func, select
from test_rules import make_docx, new_profile, rule, rule_findings, thesis, upload

from app.ai import GeminiClient
from app.models import AiAnswer

KEY = "gizli-anahtar"
ASK = rule("ai_check", {"instruction": "Yöntem de anlatılmalı"}, "abstract")


def reply(verdict="violates", explanation="Yöntem anlatılmamış.", quotes=()) -> httpx.Response:
    text = json.dumps({"verdict": verdict, "explanation": explanation, "quotes": list(quotes)})
    step = {"type": "model_output", "content": [{"type": "text", "text": text}]}
    return httpx.Response(200, json={"status": "completed", "steps": [{"type": "thought"}, step]})


@pytest.fixture
def gemini(client):
    """Gönderilen istekleri toplar; yanıt `gemini.answer` ile değiştirilir."""

    class Fake:
        requests: list[httpx.Request] = []
        answer = staticmethod(lambda _: reply())

    fake = Fake()
    fake.requests = []

    def handle(request: httpx.Request) -> httpx.Response:
        fake.requests.append(request)
        return fake.answer(request)

    client.app.state.make_ai_client = lambda: GeminiClient(
        KEY, "deneme-modeli", httpx.MockTransport(handle), sleep=lambda _: None
    )
    return fake


@pytest.fixture
def case(client):
    """Yapay zekâ kuralı olan kurumla denetlenen belge"""
    document_id = upload(client, make_docx(thesis))
    profile_id = new_profile(client, ASK)
    client.put(f"/api/documents/{document_id}/profile", json={"profile_id": profile_id})
    rule_id = client.get(f"/api/profiles/{profile_id}").json()["rules"][0]["id"]
    return document_id, f"/api/documents/{document_id}/ai-rules/{rule_id}"


def result(client, document_id: int) -> dict:
    return client.get(f"/api/documents/{document_id}/rule-report").json()["results"][0]


def approve(client, url: str) -> httpx.Response:
    return client.post(url, json={"fingerprint": client.get(url).json()["fingerprint"]})


def test_nothing_is_sent_before_approval(client, gemini, case):
    document_id, url = case
    waiting = result(client, document_id)
    assert (waiting["status"], waiting["needs_ai"]) == ("not_checked", True)
    preview = client.get(url).json()
    assert preview["text"] == "Bu çalışma uyku süresini inceler."
    assert preview["configured"] is True
    assert KEY not in json.dumps(preview)
    assert client.post(url, json={}).status_code == 422
    assert client.post(url, json={"fingerprint": "eski"}).status_code == 409
    assert gemini.requests == []


def test_only_the_section_is_sent(client, gemini, case):
    _, url = case
    assert approve(client, url).status_code == 200
    [request] = gemini.requests
    body = json.loads(request.content)
    assert request.headers["x-goog-api-key"] == KEY
    assert KEY not in str(request.url)
    assert body["store"] is False
    assert "Bu çalışma uyku süresini inceler." in body["input"]
    assert "Yöntem de anlatılmalı" in body["input"]
    # Belgenin adı, dosya adı ve öteki bölümler gitmez.
    for other in ("Uyku ve Başarı Üzerine", "tez.docx", "Kaya", "Önceki"):
        assert other not in request.content.decode() and other not in body["input"]


def test_answer_becomes_a_marked_finding(client, gemini, case):
    document_id, url = case
    gemini.answer = lambda _: reply(quotes=["uyku  süresini", "metinde olmayan söz"])
    approve(client, url)
    shown = result(client, document_id)
    assert (shown["status"], shown["method"]) == ("failed", "ai_interpretation")
    assert shown["message"] == "Yöntem anlatılmamış."
    text = client.get(f"/api/documents/{document_id}").json()["text"]
    assert [text[p["start"] : p["end"]] for p in shown["places"]] == ["uyku süresini"]
    [finding] = rule_findings(client, document_id)
    assert finding["method"] == "ai_interpretation"


@pytest.mark.parametrize(("verdict", "status"), [("meets", "passed"), ("unclear", "not_checked")])
def test_other_verdicts(client, gemini, case, verdict, status):
    document_id, url = case
    gemini.answer = lambda _: reply(verdict, "Gerekçe.")
    approve(client, url)
    shown = result(client, document_id)
    assert (shown["status"], shown["needs_ai"], shown["message"]) == (status, False, "Gerekçe.")


def test_same_text_is_sent_once_and_deleted_with_the_document(client, gemini, case, session):
    document_id, url = case
    approve(client, url)
    approve(client, url)
    assert len(gemini.requests) == 1
    client.delete(f"/api/documents/{document_id}")
    assert session.scalar(select(func.count(AiAnswer.id))) == 0


def test_changed_rule_needs_a_new_approval(client, gemini, case):
    document_id, url = case
    approve(client, url)
    rule_id = url.rsplit("/", 1)[1]
    profile_id = client.get(f"/api/documents/{document_id}").json()["profile_id"]
    changed = {**ASK, "params": {"instruction": "Amaç da anlatılmalı"}}
    client.put(f"/api/profiles/{profile_id}/rules/{rule_id}", json=changed)
    assert result(client, document_id)["needs_ai"] is True


def _fail(request):
    raise httpx.ConnectError("yok", request=request)


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (lambda _: httpx.Response(429), "sınırı doldu"),
        (lambda _: httpx.Response(403), "kabul edilmedi"),
        (lambda _: httpx.Response(400), "hata 400"),
        (lambda _: httpx.Response(503), "yanıt vermiyor"),
        (lambda _: httpx.Response(200, text="bozuk"), "okunamadı"),
        (lambda _: httpx.Response(200, json={"status": "completed", "steps": []}), "okunamadı"),
        (lambda _: httpx.Response(200, json={"status": "incomplete"}), "tamamlayamadı"),
        (_fail, "ulaşılamadı"),
    ],
)
def test_failure_is_explained_and_not_stored(client, gemini, case, answer, message):
    document_id, url = case
    gemini.answer = answer
    response = approve(client, url)
    assert response.status_code == 502
    assert message in response.json()["detail"]
    assert KEY not in response.text
    assert result(client, document_id)["needs_ai"] is True


def test_works_without_a_key(client, case):
    _, url = case
    assert client.get(url).json()["configured"] is False
    response = approve(client, url)
    assert response.status_code == 502
    assert "anahtarı tanımlı değil" in response.json()["detail"]


@pytest.mark.parametrize("scope", [None, "front_matter"])
def test_a_section_must_be_chosen(client, scope):
    profile_id = client.post("/api/profiles", json={"name": "Kurum"}).json()["id"]
    response = client.post(f"/api/profiles/{profile_id}/rules", json={**ASK, "scope": scope})
    assert response.status_code == 422
    assert "bölümü seçin" in response.json()["detail"]


# --- Hazır sorular --------------------------------------------------------------------------


@pytest.fixture
def tasks_url(client) -> str:
    return f"/api/documents/{upload(client, make_docx(thesis))}/ai-tasks"


def tasks(client, url: str) -> dict[str, dict]:
    return {task["key"]: task for task in client.get(url).json()}


def ask_task(client, url: str, key: str, option: int = 0) -> httpx.Response:
    section = tasks(client, url)[key]["options"][option]["section"]
    link = f"{url}/{key}?section={section}"
    return client.post(link, json={"fingerprint": client.get(link).json()["fingerprint"]})


def items(*quotes: str) -> httpx.Response:
    found = [{"title": "Konu", "status": "problem", "note": "Not.", "quote": q} for q in quotes]
    text = json.dumps({"items": found})
    step = {"type": "model_output", "content": [{"type": "text", "text": text}]}
    return httpx.Response(200, json={"status": "completed", "steps": [step]})


def test_ready_questions_list_sections_without_sending(client, gemini, tasks_url):
    found = tasks(client, tasks_url)
    labels = {key: [o["label"] for o in task["options"]] for key, task in found.items()}
    assert labels == {
        "abstract": ["ÖZET"],
        "consistency": ["GİRİŞ ve TARTIŞMA VE SONUÇ"],
        "language": ["ÖZET", "GİRİŞ", "Önceki çalışmalar", "TARTIŞMA VE SONUÇ"],
    }
    assert found["abstract"]["options"][0]["items"] is None
    assert gemini.requests == []


def test_ready_question_marks_the_quote(client, gemini, tasks_url):
    gemini.answer = lambda _: items("Bence IŞIK", "olmayan söz", "")
    answered = ask_task(client, tasks_url, "language", 1)
    assert answered.status_code == 200, answered.text
    shown = answered.json()["options"][1]["items"]
    text = client.get(tasks_url.removesuffix("/ai-tasks")).json()["text"]
    places = [i["place"] and text[i["place"]["start"] : i["place"]["end"]] for i in shown]
    assert places == ["Bence IŞIK", None, None]
    # Yanıt saklanır; öteki bölümün yanıtı değildir.
    options = tasks(client, tasks_url)["language"]["options"]
    assert [o["items"] is not None for o in options] == [False, True, False, False]
    ask_task(client, tasks_url, "language", 1)
    assert len(gemini.requests) == 1


def test_comparison_sends_only_two_sections(client, gemini, tasks_url):
    gemini.answer = lambda _: items()
    assert ask_task(client, tasks_url, "consistency").json()["options"][0]["items"] == []
    sent = json.loads(gemini.requests[0].content)["input"]
    assert "Uyku önemlidir" in sent and "Uyku başarıyı artırır." in sent
    assert "uyku süresini inceler" not in sent and "Eğitim Dergisi" not in sent


def test_ready_question_needs_approval_and_a_known_section(client, gemini, tasks_url):
    section = tasks(client, tasks_url)["abstract"]["options"][0]["section"]
    link = f"{tasks_url}/abstract?section={section}"
    assert client.post(link, json={"fingerprint": "eski"}).status_code == 409
    assert client.get(f"{tasks_url}/abstract?section=99999").status_code == 422
    assert client.get(f"{tasks_url}/yok?section=0").status_code == 404
    assert gemini.requests == []
