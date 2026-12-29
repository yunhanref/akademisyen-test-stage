"""Belge paneli. Alınmış sonuçları toplar; kendisi hiçbir yere istek göndermez."""

import json

import httpx
import pytest
from sqlalchemy import update
from test_ai import gemini  # noqa: F401
from test_claims import CLAIM, UNCITED, answers, openalex, paper, run  # noqa: F401
from test_rules import make_docx, new_profile, rule, upload

from app.models import Reference, VerificationStatus

ORDER = ["high", "medium", "low", "info"]


@pytest.fixture
def document_id(client) -> int:
    return upload(client, make_docx(paper))


def overview(client, document_id: int) -> dict:
    response = client.get(f"/api/documents/{document_id}/overview")
    assert response.status_code == 200, response.text
    view = response.json()
    view["status"] = {check["key"]: check["status"] for check in view["checks"]}
    return view


def of(view: dict, check: str, part: str = "findings") -> list[dict]:
    return [item for item in view[part] if item["check"] == check]


def task_reply(*items: tuple[str, str, str]) -> httpx.Response:
    rows = [{"title": t, "status": s, "note": n, "quote": ""} for t, s, n in items]
    part = {"type": "text", "text": json.dumps({"items": rows})}
    step = {"type": "model_output", "content": [part]}
    return httpx.Response(200, json={"status": "completed", "steps": [step]})


def ask_everything(client, document_id: int) -> None:
    for item in client.get(f"/api/documents/{document_id}/ai-general").json()["items"]:
        url = f"/api/documents/{document_id}/ai-tasks/{item['task']}?section={item['section']}"
        response = client.post(url, json={"fingerprint": item["fingerprint"]})
        assert response.status_code == 200, response.text


def test_new_document_shows_local_results_and_sends_nothing(
    client,
    gemini,  # noqa: F811
    openalex,  # noqa: F811
    document_id,
):
    view = overview(client, document_id)
    assert view["status"] == {
        "headings": "done",
        "citations": "done",
        "references": "not_run",
        "rules": "not_run",
        "ai": "not_run",
        "claims": "not_run",
    }
    assert "citation_not_in_bibliography" in {item["code"] for item in of(view, "citations")}
    severities = [ORDER.index(item["severity"]) for item in view["findings"]]
    assert severities == sorted(severities)
    assert (view["models"], view["profile_name"]) == ([], None)
    assert view["word_count"] > 0
    assert gemini.requests == openalex.requests == []


def test_failed_rule_keeps_its_severity_and_ai_rule_waits(client, document_id):
    missing = {**rule("required_sections", {"sections": ["method"]}), "severity": "low"}
    question = rule("ai_check", {"instruction": "Yöntem anlatılmalı"}, "abstract")
    profile_id = new_profile(client, missing, question)
    client.put(f"/api/documents/{document_id}/profile", json={"profile_id": profile_id})
    view = overview(client, document_id)
    [finding] = of(view, "rules")
    assert (finding["severity"], finding["method"]) == ("low", "deterministic")
    assert isinstance(finding["evidence"]["rule_id"], int)
    check = next(item for item in view["checks"] if item["key"] == "rules")
    assert (check["status"], check["done"], check["total"]) == ("partial", 1, 2)
    # Sorulmamış kural "karar verilemedi" değildir.
    assert of(view, "rules", "undecided") == []


def test_ai_answers_become_findings_but_never_high(client, gemini, document_id):  # noqa: F811
    gemini.answer = lambda _: task_reply(
        ("Amaç", "good", "Var."),
        ("Yöntem", "problem", "Yazılmamış."),
        ("Bulgu", "unclear", "Belirsiz."),
    )
    ask_everything(client, document_id)
    view = overview(client, document_id)
    assert view["status"]["ai"] == "done"
    found = of(view, "ai")
    assert {(item["code"], item["severity"]) for item in found} == {
        ("ai_abstract", "medium"),
        ("ai_language", "low"),
    }
    assert all(item["message"] == "Yöntem: Yazılmamış." for item in found)
    assert {item["method"] for item in found} == {"ai_interpretation"}
    assert [item["message"] for item in of(view, "ai", "undecided")] == ["Bulgu: Belirsiz."]
    assert view["models"] == ["deneme-modeli"]


@pytest.mark.parametrize(
    ("verdict", "severity"), [("contradicts", "medium"), ("partial", "low"), ("supported", None)]
)
def test_claims_are_added_with_their_basis(
    client,
    gemini,  # noqa: F811
    openalex,  # noqa: F811
    document_id,
    verdict,
    severity,
):
    gemini.answer = answers(verdict=verdict)
    run(client, f"/api/documents/{document_id}/claims")
    view = overview(client, document_id)
    text = client.get(f"/api/documents/{document_id}").json()["text"]
    by_code = {item["code"]: item for item in of(view, "claims")}
    uncited = by_code.pop("claim_uncited")
    assert (uncited["severity"], text[uncited["start"] : uncited["end"]]) == ("low", UNCITED)
    if severity is None:
        assert by_code == {}
    else:
        item = by_code[f"claim_{verdict}"]
        assert (item["severity"], text[item["start"] : item["end"]]) == (severity, CLAIM)
        assert item["evidence"]["quote"] == "yalnızca birinci sınıflarda"
    # Özeti bulunamayan kaynak sorun değil, karar verilemeyen sonuçtur.
    assert ["Demir" in item["message"] for item in of(view, "claims", "undecided")] == [True]
    assert view["status"]["claims"] == "done"


def test_unreachable_sources_leave_the_check_partial(client, session, document_id):
    client.post(f"/api/documents/{document_id}/verification")
    view = overview(client, document_id)
    check = next(item for item in view["checks"] if item["key"] == "references")
    assert (check["status"], check["done"], check["total"]) == ("partial", 0, 2)
    assert len(of(view, "references", "undecided")) == 2
    session.execute(update(Reference).values(verification_status=VerificationStatus.VERIFIED))
    session.commit()
    assert overview(client, document_id)["status"]["references"] == "done"


def test_document_without_bibliography(client):
    def build(document) -> None:
        document.add_paragraph("Kaynakçasız bir çalışma, bölümü de yok.")

    view = overview(client, upload(client, make_docx(build)))
    assert view["status"] == {
        "headings": "unavailable",
        "citations": "unavailable",
        "references": "unavailable",
        "rules": "not_run",
        "ai": "unavailable",
        "claims": "unavailable",
    }


def test_too_long_section_is_reported(client):
    def build(document) -> None:
        document.add_heading("1. GİRİŞ", 1)
        for _ in range(70):
            document.add_paragraph("Uyku ile başarı arasında bir ilişki vardır. " * 22)

    view = overview(client, upload(client, make_docx(build)))
    [item] = of(view, "ai", "undecided")
    assert "kadar uzun" in item["message"]


def test_missing_document(client):
    assert client.get("/api/documents/9/overview").status_code == 404
