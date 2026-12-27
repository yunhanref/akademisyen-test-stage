import io
import time
from pathlib import Path

import docx
import pytest
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

from app.analyzers.presets import PRESETS
from app.analyzers.rules import RuleType, parse_rule

SAMPLES = Path(__file__).resolve().parents[2] / "samples"
WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def make_docx(build) -> bytes:
    document = docx.Document()
    build(document)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def thesis(document) -> None:
    document.add_paragraph("Uyku ve Başarı Üzerine Bir İnceleme", style="Title")
    document.add_heading("ÖZET", 1)
    document.add_paragraph("Bu çalışma uyku süresini inceler.")
    document.add_paragraph("Anahtar Kelimeler: uyku, başarı, öğrenci")
    document.add_heading("1. GİRİŞ", 1)
    document.add_paragraph("Uyku önemlidir (Kaya, 2020). Bence IŞIK da etkilidir.")
    document.add_heading("1.1. Önceki çalışmalar", 2)
    document.add_paragraph("Konu daha önce de incelendi (Kaya, 2020).")
    document.add_heading("2. TARTIŞMA VE SONUÇ", 1)
    document.add_paragraph("Uyku başarıyı artırır.")
    document.add_heading("KAYNAKÇA", 1)
    document.add_paragraph("Kaya, A. (2020). Uyku ve başarı. Eğitim Dergisi, 5(2), 10-20.")


def upload(client, data: bytes, name: str = "tez.docx") -> int:
    response = client.post("/api/documents", files={"file": (name, data, WORD)})
    assert response.status_code == 201, response.text
    return response.json()["id"]


@pytest.fixture
def thesis_id(client) -> int:
    return upload(client, make_docx(thesis))


def rule(rule_type: str, params: dict, scope: str | None = None) -> dict:
    return {"rule_type": rule_type, "params": params, "scope": scope}


def try_rule(client, document_id: int, *args) -> dict:
    response = client.post(f"/api/documents/{document_id}/rule-test", json=rule(*args))
    assert response.status_code == 200, response.text
    return response.json()


def new_profile(client, *rules: dict, name: str = "Örnek Enstitü") -> int:
    profile_id = client.post("/api/profiles", json={"name": name}).json()["id"]
    for one in rules:
        response = client.post(f"/api/profiles/{profile_id}/rules", json=one)
        assert response.status_code == 201, response.text
    return profile_id


def rule_findings(client, document_id: int) -> list[dict]:
    findings = client.get(f"/api/documents/{document_id}/audit").json()["findings"]
    return [f for f in findings if f["code"].startswith("rule_")]


# --- Kural türleri --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("args", "status"),
    [
        (("word_count", {"max": 5}, "abstract"), "passed"),
        (("word_count", {"min": 6}, "abstract"), "failed"),
        (("word_count", {"min": 6}, "method"), "not_checked"),
        # Alt bölümün metni de sayılır.
        (("word_count", {"min": 13}, "introduction"), "passed"),
        (("item_count", {"min": 3, "max": 3}, "keywords"), "passed"),
        (("item_count", {"max": 2}, "keywords"), "failed"),
        (("item_count", {"min": 2}, "references"), "failed"),
        (("item_count", {"min": 2}, "keywords_en"), "not_checked"),
        # "Tartışma ve Sonuç" iki bölümü de karşılar.
        (("required_sections", {"sections": ["discussion", "conclusion"]}), "passed"),
        (("required_sections", {"sections": ["method", "conclusion"]}), "failed"),
        (("required_sections", {"sections": ["Özgeçmiş"]}), "failed"),
        (("required_sections", {"sections": ["önceki çalışmalar"]}), "passed"),
        (("section_order", {"sections": ["abstract", "introduction", "references"]}), "passed"),
        (("section_order", {"sections": ["introduction", "abstract"]}), "failed"),
        (("section_order", {"sections": ["abstract", "method"]}), "not_checked"),
        (("heading_format", {"level": 1, "case": "upper"}), "passed"),
        (("heading_format", {"level": 1, "case": "title"}), "failed"),
        (("heading_format", {"level": 1, "numbered": True}), "passed"),
        (("heading_format", {"level": 2, "case": "title"}), "failed"),
        (("heading_format", {"level": 2, "case": "sentence"}), "passed"),
        (("heading_format", {"level": 3, "case": "title"}), "not_checked"),
        (("citation_style", {"style": "apa"}), "passed"),
        (("citation_style", {"style": "ieee"}), "failed"),
        (("reference_fields", {"fields": ["DOI"]}), "failed"),
        (("reference_fields", {"fields": ["page"]}), "passed"),
        (("reference_fields", {"fields": ["DOI"], "reference_type": "book"}), "not_checked"),
        (("text_pattern", {"pattern": "bence", "mode": "forbidden"}), "failed"),
        (("text_pattern", {"pattern": "ışık", "mode": "required"}), "passed"),
        # "başarı", "başarıyı" içinde aranmaz.
        (("text_pattern", {"pattern": "başar", "mode": "forbidden"}), "passed"),
        (("text_pattern", {"pattern": "bence", "mode": "forbidden"}, "abstract"), "passed"),
        (("text_pattern", {"pattern": r"\d{4}", "mode": "required", "is_regex": True}), "passed"),
    ],
)
def test_rule_result(client, thesis_id, args, status) -> None:
    result = try_rule(client, thesis_id, *args)
    assert (result["status"], result["message"] != "") == (status, True), result


def test_places_point_at_the_text(client, thesis_id) -> None:
    text = client.get(f"/api/documents/{thesis_id}").json()["text"]
    result = try_rule(client, thesis_id, "text_pattern", {"pattern": "BENCE", "mode": "forbidden"})
    assert [text[p["start"] : p["end"]] for p in result["places"]] == ["Bence"]
    result = try_rule(client, thesis_id, "heading_format", {"level": 2, "case": "title"})
    assert [text[p["start"] : p["end"]] for p in result["places"]] == ["1.1. Önceki çalışmalar"]


def test_document_name_is_not_a_section_heading(client) -> None:
    def build(document):
        document.add_heading("Uyku ve Başarı Üzerine Bir İnceleme", 1)
        document.add_heading("GİRİŞ", 1)
        document.add_paragraph("Uyku önemlidir.")

    document_id = upload(client, make_docx(build))
    url = f"/api/documents/{document_id}"
    upper = ("heading_format", {"level": 1, "case": "upper"})
    profile_id = new_profile(client, rule(*upper))
    client.put(f"{url}/profile", json={"profile_id": profile_id})
    assert len(rule_findings(client, document_id)) == 1
    client.patch(url, json={"title": "Uyku ve Başarı Üzerine Bir İnceleme"})
    assert rule_findings(client, document_id) == []
    client.delete(f"{url}/title")
    assert len(rule_findings(client, document_id)) == 1


def test_slow_pattern_is_stopped(client) -> None:
    def build(document):
        document.add_heading("Giriş", 1)
        document.add_paragraph("a" * 5000 + "!")

    document_id = upload(client, make_docx(build))
    started = time.monotonic()
    result = try_rule(
        client,
        document_id,
        "text_pattern",
        {"pattern": r"(a|aa)+$", "mode": "forbidden", "is_regex": True},
    )
    assert result["status"] == "not_checked"
    assert time.monotonic() - started < 5


@pytest.mark.parametrize(
    "args",
    [
        ("word_count", {}),
        ("word_count", {"min": 5, "max": 2}),
        ("word_count", {"min": 5, "typo": 1}),
        ("item_count", {"max": 5}),
        ("citation_style", {"style": "apa"}, "abstract"),
        ("heading_format", {"level": 1}),
        ("text_pattern", {"pattern": "(", "mode": "forbidden", "is_regex": True}),
        ("text_pattern", {"pattern": "a*", "mode": "forbidden", "is_regex": True}),
        ("text_pattern", {"pattern": "  ", "mode": "forbidden"}),
        ("paragraph_format", {"target": "body"}),
        ("paragraph_format", {"target": "heading1", "size": 12}, "abstract"),
        ("page_margins", {}),
    ],
)
def test_invalid_rule_is_refused_with_a_reason(client, args) -> None:
    profile_id = new_profile(client)
    response = client.post(f"/api/profiles/{profile_id}/rules", json=rule(*args))
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], str)
    assert client.get(f"/api/profiles/{profile_id}").json()["rules"] == []


# --- Word biçimi ----------------------------------------------------------------------------


def formatted(document) -> None:
    normal = document.styles["Normal"]
    normal.font.name, normal.font.size = "Times New Roman", Pt(12)
    normal.paragraph_format.line_spacing = 1.5
    section = document.sections[0]
    section.left_margin, section.right_margin = Cm(4), Cm(2.5)
    document.add_heading("GİRİŞ", 1)
    good = document.add_paragraph("Stilden gelen biçim doğrudur.")
    good.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    bad = document.add_paragraph()
    bad.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    run = bad.add_run("Elle verilen biçim yanlıştır.")
    run.font.name, run.font.size = "Arial", Pt(11)
    # Tek kelimelik vurgu paragrafın biçimini değiştirmez.
    bad.add_run(" x").font.size = Pt(12)
    document.add_paragraph("Tablo 1. Değerler")
    document.add_table(rows=1, cols=2).rows[0].cells[0].text = "Hücre"


BODY = {
    "target": "body",
    "font": "Times New Roman",
    "size": 12,
    "line_spacing": 1.5,
    "alignment": "justify",
}


def test_word_format_is_measured_through_styles(client) -> None:
    document_id = upload(client, make_docx(formatted))
    text = client.get(f"/api/documents/{document_id}").json()["text"]
    result = try_rule(client, document_id, "paragraph_format", BODY)
    assert result["status"] == "failed"
    # Tablo ve tablo adı ana metin sayılmaz.
    assert [text[p["start"] : p["end"]] for p in result["places"]] == [
        "Elle verilen biçim yanlıştır. x"
    ]
    assert result["details"] == ["yazı tipi Arial: 1 paragraf", "11 punto: 1 paragraf"]


def test_title_format(client, thesis_id) -> None:
    centered = {"target": "title", "alignment": "center"}
    result = try_rule(client, thesis_id, "paragraph_format", centered)
    assert result["details"] == ["sola yaslı: 1 paragraf"]


@pytest.mark.parametrize(
    ("margins", "status"),
    [({"left": 4, "right": 2.5}, "passed"), ({"left": 3}, "failed")],
)
def test_page_margins(client, margins, status) -> None:
    document_id = upload(client, make_docx(formatted))
    assert try_rule(client, document_id, "page_margins", margins)["status"] == status


def test_pdf_format_is_never_called_correct(client) -> None:
    data = (SAMPLES / "hatali-tr.pdf").read_bytes()
    response = client.post("/api/documents", files={"file": ("tez.pdf", data, "application/pdf")})
    document_id = response.json()["id"]
    for args in (("paragraph_format", BODY), ("page_margins", {"left": 4})):
        result = try_rule(client, document_id, *args)
        assert result["status"] == "not_checked"
        assert "PDF" in result["message"]


# --- Profiller ------------------------------------------------------------------------------


def test_new_institution_and_rule_need_no_code(client, thesis_id) -> None:
    profile_id = new_profile(client, rule("word_count", {"min": 100}, "abstract"))
    chosen = client.put(f"/api/documents/{thesis_id}/profile", json={"profile_id": profile_id})
    assert chosen.json()["profile_id"] == profile_id
    [finding] = rule_findings(client, thesis_id)
    assert finding["code"] == "rule_word_count"

    [saved] = client.get(f"/api/profiles/{profile_id}").json()["rules"]
    assert saved["description"] == saved["name"] == "Özet: en az 100 kelime"
    # Kural değişince belge kendiliğinden yeniden denetlenir.
    url = f"/api/profiles/{profile_id}/rules/{saved['id']}"
    client.put(url, json=rule("word_count", {"min": 2}, "abstract"))
    client.get(f"/api/documents/{thesis_id}")
    assert rule_findings(client, thesis_id) == []


def test_inactive_rule_is_skipped(client, thesis_id) -> None:
    draft = rule("word_count", {"min": 100}, "abstract") | {"is_active": False}
    profile_id = new_profile(client, draft)
    client.put(f"/api/documents/{thesis_id}/profile", json={"profile_id": profile_id})
    assert rule_findings(client, thesis_id) == []
    assert client.get(f"/api/documents/{thesis_id}/rule-report").json()["results"] == []


def test_same_document_differs_between_institutions(client) -> None:
    def build(document):
        document.add_heading("Özet", 1)
        document.add_paragraph("kelime " * 300)
        document.add_heading("Anahtar Kelimeler", 1)
        document.add_paragraph("a1, b2, c3, d4, e5, f6, g7")

    document_id = upload(client, make_docx(build))
    results = {}
    for preset in PRESETS:
        profile = client.post("/api/profiles", json={"preset": preset}).json()
        report = client.get(
            f"/api/documents/{document_id}/rule-report", params={"profile_id": profile["id"]}
        ).json()
        assert report["passed"] + report["failed"] + report["not_checked"] == len(profile["rules"])
        results[preset] = {r["description"]: r["status"] for r in report["results"]}
    assert results["baskent-fbe"]["Anahtar kelimeler: en fazla 5 adet"] == "failed"
    assert results["baskent-fbe"]["Özet: en fazla 400 kelime"] == "passed"
    assert results["topkapi"]["Özet: en az 200 kelime"] == "passed"
    assert not any("Anahtar" in description for description in results["topkapi"])
    # Karşılaştırmak belgenin seçimini değiştirmez.
    assert client.get(f"/api/documents/{document_id}").json()["profile_id"] is None


@pytest.mark.parametrize("preset", PRESETS)
def test_preset_rules_are_valid_and_cite_the_guide(preset) -> None:
    for one in PRESETS[preset]["rules"]:
        parse_rule(RuleType(one["rule_type"]), one["params"], one["scope"])
        assert one["source_clause"].startswith("PDF s. ")


def test_document_lists_the_sections_the_institution_requires(client, thesis_id) -> None:
    wanted = {"sections": ["introduction", "conclusion", "method", "Özgeçmiş"]}
    profile_id = new_profile(client, rule("required_sections", wanted))
    url = f"/api/documents/{thesis_id}"
    assert client.get(url).json()["required_sections"] == []
    document = client.put(f"{url}/profile", json={"profile_id": profile_id}).json()
    starts = {s["heading"]: s["start"] for s in document["sections"]}
    assert document["required_sections"] == [
        {"section": "introduction", "start": starts["1. GİRİŞ"]},
        {"section": "conclusion", "start": starts["2. TARTIŞMA VE SONUÇ"]},
        {"section": "method", "start": None},
        {"section": "Özgeçmiş", "start": None},
    ]


def test_topic_ignores_the_wanted_value(client, thesis_id) -> None:
    topics = {
        try_rule(client, thesis_id, "word_count", limits, "abstract")["topic"]
        for limits in ({"max": 400}, {"min": 200})
    }
    assert topics == {"Özet: kelime sayısı"}


def test_copy_is_independent(client) -> None:
    source_id = new_profile(client, rule("word_count", {"max": 400}, "abstract"))
    copy = client.post("/api/profiles", json={"copy_of": source_id}).json()
    assert copy["name"] == "Örnek Enstitü (kopya)"
    client.delete(f"/api/profiles/{copy['id']}/rules/{copy['rules'][0]['id']}")
    assert client.get(f"/api/profiles/{copy['id']}").json()["rule_count"] == 0
    assert client.get(f"/api/profiles/{source_id}").json()["rule_count"] == 1


def test_names_are_required_and_unique(client) -> None:
    new_profile(client)
    assert client.post("/api/profiles", json={"name": "Örnek Enstitü"}).status_code == 409
    assert client.post("/api/profiles", json={"name": "  "}).status_code == 422


def test_deleting_a_profile_keeps_the_document(client, thesis_id) -> None:
    profile_id = new_profile(client, rule("word_count", {"min": 100}, "abstract"))
    client.put(f"/api/documents/{thesis_id}/profile", json={"profile_id": profile_id})
    assert client.delete(f"/api/profiles/{profile_id}").status_code == 204
    assert client.get(f"/api/documents/{thesis_id}").json()["profile_id"] is None
    assert rule_findings(client, thesis_id) == []
    assert client.get(f"/api/documents/{thesis_id}/rule-report").status_code == 422


def test_unknown_ids(client, thesis_id) -> None:
    url = f"/api/documents/{thesis_id}"
    assert client.put(f"{url}/profile", json={"profile_id": 99}).status_code == 404
    assert client.get(f"{url}/rule-report", params={"profile_id": 99}).status_code == 404
    assert client.get("/api/profiles/99").status_code == 404
