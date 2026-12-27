"""Kaynakça ayrıştırma, atıf eşleştirme, künye doğrulama ve stil dönüşümü."""

import time

import httpx
import pytest
from test_documents import upload

from app.analyzers.audit import audit_citations
from app.analyzers.citations import expand_numbers
from app.analyzers.conversion import CitationStyle, convert
from app.analyzers.references import missing_fields, parse_fields, split_entries, year_of
from app.analyzers.verification import verify
from app.documents.structure import SectionMark, make_segments
from app.models import AnalysisModule, AnalysisRun, RunStatus, VerificationStatus
from app.sources import SourceClient, SourceUnavailable

# --- Yardımcılar ------------------------------------------------------------------------


def audit(body: str, bibliography: str):
    text = f"Giriş\n{body}\nKaynakça\n{bibliography}"
    marks = [
        SectionMark(0, "Giriş", "introduction"),
        SectionMark(text.index("\nKaynakça\n") + 1, "Kaynakça", "references"),
    ]
    return audit_citations(text, make_segments(text, marks))


def codes(result) -> list[str]:
    return sorted(finding.code for finding in result.findings)


def ieee(number: int, title: str) -> str:
    return f"[{number}] A. Ak, “{title},” Eğitim Dergisi, c. 1, ss. 1–2, 2020."


def client_with(handler) -> SourceClient:
    return SourceClient(transport=httpx.MockTransport(handler), sleep=lambda _: None)


WAKEFIELD = {
    "DOI": "10.1016/s0140-6736(97)11096-0",
    "title": ["RETRACTED: Ileal-lymphoid-nodular hyperplasia in children"],
    "author": [{"family": "Wakefield", "given": "AJ"}, {"family": "Murch", "given": "SH"}],
    "container-title": ["The Lancet"],
    "volume": "351",
    "issue": "9103",
    "page": "637-641",
    "issued": {"date-parts": [[1998, 2]]},
    "updated-by": [
        {"DOI": "10.1016/s0140-6736(04)15715-2", "type": "correction"},
        {"DOI": "10.1016/s0140-6736(10)60175-4", "type": "retraction"},
    ],
}
WEBER = {
    "DOI": "10.1007/s40979-023-00146-z",
    "title": ["Testing of detection tools for AI-generated text"],
    "author": [{"family": "Weber-Wulff"}, {"family": "Anohina-Naumeca"}],
    "container-title": ["International Journal for Educational Integrity"],
    "volume": "19",
    "article-number": "26",
    "issued": {"date-parts": [[2023, 12, 25]]},
}


def sources(request: httpx.Request) -> httpx.Response:
    """Crossref'te iki yayın bilen, gerisini tanımayan kaynaklar"""
    path = httpx.URL(request.url).path.lower()
    if request.url.host == "doi.org":
        return httpx.Response(404, json={"responseCode": 100})
    if request.url.host == "api.openalex.org":
        return httpx.Response(200, json={"results": []})
    if "query.bibliographic" in request.url.params:
        found = "Testing of detection" in request.url.params["query.bibliographic"]
        return httpx.Response(200, json={"message": {"items": [WEBER] if found else []}})
    if "11096-0" in path:
        return httpx.Response(200, json={"message": WAKEFIELD})
    return httpx.Response(404, text="Resource not found.")


# --- Ayrıştırma ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("entry", "expected"),
    [
        (
            "Yılmaz, İ. ve Çağlar Öz, Ş. (2020a). Başarı nasıl ölçülür? Eğitim ve Bilim, "
            "45(201), 12-30. https://doi.org/10.1/x.1",
            {
                "type": "article-journal",
                "title": "Başarı nasıl ölçülür?",
                "container-title": "Eğitim ve Bilim",
                "volume": "45",
                "issue": "201",
                "page": "12-30",
                "year-suffix": "a",
            },
        ),
        (
            "W. Liang ve J. Zou, “GPT detectors are biased,” Patterns, c. 4, sy. 7, 100779, "
            "2023, doi: 10.1016/j.patter.2023.100779.",
            {
                "container-title": "Patterns",
                "volume": "4",
                "issue": "7",
                "number": "100779",
                "DOI": "10.1016/j.patter.2023.100779",
            },
        ),
        (
            "A. J. Wakefield vd., “Ileal hyperplasia,” The Lancet, c. 351, ss. 637–641, 1998, "
            "doi: 10.1016/S0140-6736(97)11096-0.",
            {"DOI": "10.1016/S0140-6736(97)11096-0", "authors-shortened": True, "page": "637-641"},
        ),
        (
            "Walters WH, Wilder EI. Fabrication and errors. Sci Rep. 2023;13(1):14045.",
            {"title": "Fabrication and errors", "container-title": "Sci Rep", "volume": "13"},
        ),
        (
            "Demir, A. (2019). Okulda teknoloji [Yayımlanmamış yüksek lisans tezi, Gazi "
            "Üniversitesi].",
            {"type": "thesis", "title": "Okulda teknoloji", "publisher": "Gazi Üniversitesi"},
        ),
        (
            "Kaya, B. (2017). Okulda ölçme. A. Yıldız (Ed.), Eğitimde değerlendirme içinde "
            "(ss. 45-60). Nobel.",
            {"type": "chapter", "container-title": "Eğitimde değerlendirme", "publisher": "Nobel"},
        ),
        (
            "Büyüköztürk, Ş. (2018). Veri analizi el kitabı (24. bs.). Pegem Akademi.",
            {"type": "book", "title": "Veri analizi el kitabı (24. bs.)"},
        ),
    ],
)
def test_reference_fields(entry, expected):
    fields = parse_fields(entry)
    assert {key: fields.get(key) for key in expected} == expected
    assert fields["author"] and year_of(fields)


def test_missing_fields_are_reported_not_invented():
    fields = parse_fields("D. Weber-Wulff vd., “Testing of tools,” Journal of Integrity, 2023.")
    assert missing_fields(fields) == ["volume", "page"]
    assert "volume" not in fields


def test_unknown_layout_is_not_called_incomplete():
    result = audit("Metin.", "Düzensiz bir kayıt metni burada duruyor ama biçimi hiç belli değil")
    assert codes(result) == ["reference_not_cited", "reference_not_parsed"]


def test_entries_are_split():
    text = (
        "Kitaplar\nvan der Berg, H. (2012). Work. Sage.\nYılmaz, A. (2020). Uzun bir başlık.\n"
        "https://doi.org/10.1234/abc"
    )
    ranges, start = [], 0
    for line in text.split("\n"):
        ranges.append((start, start + len(line)))
        start += len(line) + 1
    entries = split_entries(text, ranges)
    assert [entry.fields["author"][0]["family"] for entry in entries] == ["van der Berg", "Yılmaz"]
    assert entries[1].fields["DOI"] == "10.1234/abc"
    assert text[entries[1].start : entries[1].end].endswith("10.1234/abc")


# --- Eşleştirme ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "numbers"),
    [
        ("[3]", [3]),
        ("[3, 5–7]", [3, 5, 6, 7]),
        ("[5]–[7]", [5, 6, 7]),
        ("[3, s. 12]", [3]),
        ("[0, 1]", []),
        ("[9-2]", []),
    ],
)
def test_number_ranges(raw, numbers):
    assert expand_numbers(raw) == numbers


def test_example_on_the_guideline_cover():
    bibliography = "\n".join(ieee(n, f"Çalışma başlığı {n}") for n in (1, 2, 3, 4))
    result = audit("Bir [1], iki [2, 3] ve beş [5].", bibliography)
    assert [(f.code, f.message.split()[0]) for f in result.findings] == [
        ("citation_not_in_bibliography", "[5]"),
        ("reference_not_cited", "[4]"),
    ]


def test_word_automatic_numbers_come_from_order():
    result = audit("Bir [1] ve [3].", "\n".join(ieee(n, f"Başlık numara {n}")[4:] for n in (1, 2)))
    assert codes(result) == ["citation_not_in_bibliography", "reference_not_cited"]


TURKISH = "\n".join(
    [
        "Işık, D. (2015). Işığın kırılması. Fizik Dergisi, 4(1), 1-9.",
        "Türkiye İstatistik Kurumu. (2021). Hanehalkı araştırması. https://data.tuik.gov.tr/x",
        "Yılmaz, İ. (2020a). Birinci başlık. Eğitim ve Bilim, 45(201), 12-30.",
        "Yılmaz, İ. (2020b). İkinci başlık. Eğitim ve Bilim, 45(202), 12-30.",
    ]
)


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("(IŞIK, 2015; TÜİK, 2021). Yılmaz’ın (2020a, s. 1998) ve (Yılmaz, 2020b) işi.", []),
        ("(Işık, 2015), (TÜİK, 2021) ve (Yılmaz, 2020a, b).", []),
        (
            "(Işık, 2015), (TÜİK, 2021), (Yılmaz, 2020).",
            ["citation_ambiguous"],
        ),
        (
            "(Işık, 2016), (TÜİK, 2021), (Yılmaz, 2020a, 2020b).",
            ["citation_year_mismatch"],
        ),
        (
            "(Işık, 2015), (TÜİK, 2021), (Yılmaz, 2020a, 2020b). Demir vd. (2018) da.",
            ["citation_not_in_bibliography"],
        ),
        # Atıf olmayanlar ve ikincil kaynak
        (
            "(Ocak 2020), (Mart, 2021), İkinci Dünya Savaşı (1939). (Bloom, 1956, akt. Işık, "
            "2015), (TÜİK, 2021), (Yılmaz, 2020a, 2020b).",
            [],
        ),
    ],
)
def test_author_date_matching(body, expected):
    assert codes(audit(body, TURKISH)) == expected


def test_without_bibliography_nothing_is_called_missing(client):
    detail = upload(client, "hatali-tr.pdf").json()
    start = next(s["start"] for s in detail["sections"] if s["role"] == "references")
    url = f"/api/documents/{detail['id']}/sections/{start}"
    changed = client.patch(url, json={"role": "appendix"}).json()["audit"]
    assert changed["has_bibliography"] is False
    assert changed["findings"] == changed["references"] == []


# --- API ve örnek belgeler ------------------------------------------------------------------


def test_upload_reports_the_known_errors(client):
    detail = upload(client, "hatali-tr.pdf").json()
    found = [(f["code"], detail["text"][f["start"] :][:3]) for f in detail["audit"]["findings"]]
    assert found == [
        ("citation_not_in_bibliography", "[5]"),
        ("reference_incomplete", "[3]"),
        ("reference_not_cited", "[4]"),
    ]
    assert client.get(f"/api/documents/{detail['id']}").json()["audit"] == detail["audit"]


@pytest.mark.parametrize("name", ["temiz-tr.docx", "iki-sutun-en.pdf"])
def test_clean_documents_have_no_findings(client, name):
    result = upload(client, name).json()["audit"]
    assert result["findings"] == []
    assert all(reference["cited"] for reference in result["references"])


def test_verification_results(app, client):
    app.state.make_source_client = lambda: client_with(sources)
    document_id = upload(client, "hatali-tr.pdf").json()["id"]
    assert client.post(f"/api/documents/{document_id}/verification").status_code == 202
    result = client.get(f"/api/documents/{document_id}/audit").json()
    assert result["verification"] == {"status": "completed", "done": 6, "total": 6, "error": None}
    by_label = {reference["label"]: reference for reference in result["references"]}
    assert by_label["[3]"]["status"] == "verified"
    additions = {a["field"]: a["source"] for a in by_label["[3]"]["verification"]["additions"]}
    assert additions == {"volume": "19", "page": "26", "DOI": "10.1007/s40979-023-00146-z"}
    assert by_label["[7]"]["status"] == "not_found"
    assert by_label["[6]"]["verification"]["retracted"] is True
    retracted = next(f for f in result["findings"] if f["code"] == "reference_retracted")
    assert retracted["evidence"]["retraction_notice"].endswith("60175-4")

    # Bölüm düzeltmesi doğrulama sonucunu silmez.
    client.put(f"/api/documents/{document_id}/ignored/0")
    after = client.get(f"/api/documents/{document_id}/audit").json()
    assert [r["status"] for r in after["references"]] == [r["status"] for r in result["references"]]
    assert "reference_retracted" in [f["code"] for f in after["findings"]]


def test_offline_means_unchecked_and_keeps_earlier_results(app, client):
    document_id = upload(client, "hatali-tr.pdf").json()["id"]
    url = f"/api/documents/{document_id}"
    offline = app.state.make_source_client
    client.post(f"{url}/verification")
    result = client.get(f"{url}/audit").json()
    assert {r["status"] for r in result["references"]} == {"unchecked"}
    assert not any(f["method"] == "data_source" for f in result["findings"])

    app.state.make_source_client = lambda: client_with(sources)
    client.post(f"{url}/verification")
    online = client.get(f"{url}/audit").json()["references"]
    app.state.make_source_client = offline
    client.post(f"{url}/verification")
    assert client.get(f"{url}/audit").json()["references"] == online


def test_interrupted_run_is_not_left_running(client, session):
    from app.analyzers.service import fail_interrupted_runs

    document_id = upload(client, "temiz-tr.docx").json()["id"]
    run = AnalysisRun(
        document_id=document_id, module=AnalysisModule.REFERENCES, status=RunStatus.RUNNING
    )
    session.add(run)
    session.commit()
    fail_interrupted_runs(client.app.state.engine)
    session.refresh(run)
    assert run.status is RunStatus.FAILED


# --- Doğrulama kuralları ----------------------------------------------------------------------

FIELDS = parse_fields(
    "Weber-Wulff, D. (2022). Testing of detection tools for AI-generated text. X, 1, 5."
)


def test_differences_are_listed_side_by_side():
    result = verify(FIELDS, client_with(sources))
    assert result.status is VerificationStatus.MISMATCH
    assert {d["field"]: (d["document"], d["source"]) for d in result.differences} == {
        "author": ("Weber-Wulff", "Weber-Wulff, Anohina-Naumeca"),
        "issued": ("2022", "2023"),
        "container-title": ("X", "International Journal for Educational Integrity"),
        "page": ("5", "26"),
        "volume": ("1", "19"),
    }


def test_registered_doi_outside_the_sources_is_unchecked():
    def handler(request):
        if request.url.host == "doi.org":
            return httpx.Response(200, json={"responseCode": 1})
        return httpx.Response(404)

    result = verify({**FIELDS, "DOI": "10.5281/zenodo.1"}, client_with(handler))
    assert result.status is VerificationStatus.UNCHECKED


def test_doi_of_another_work_is_a_mismatch():
    fields = {"title": "Okulda ölçme ve değerlendirme", "DOI": WAKEFIELD["DOI"]}
    result = verify(fields, client_with(sources))
    assert result.status is VerificationStatus.MISMATCH
    assert "başka bir yayına" in result.note


def test_correction_is_not_retraction():
    corrected = {**WAKEFIELD, "updated-by": WAKEFIELD["updated-by"][:1]}
    client = client_with(lambda _: httpx.Response(200, json={"message": corrected}))
    assert client.crossref_by_doi("10.1/x").retracted is False


def test_rate_limit_is_retried_then_reported():
    answers = iter([httpx.Response(429), httpx.Response(200, json={"message": WEBER})])
    assert client_with(lambda _: next(answers)).crossref_by_doi("10.1/x").volume == "19"
    with pytest.raises(SourceUnavailable):
        client_with(lambda _: httpx.Response(429)).crossref_by_doi("10.1/x")


def test_only_bibliographic_data_leaves_the_computer(app, client):
    sent: list[httpx.Request] = []

    def handler(request):
        sent.append(request)
        return sources(request)

    app.state.make_source_client = lambda: client_with(handler)
    document_id = upload(client, "hatali-tr.pdf").json()["id"]
    client.post(f"/api/documents/{document_id}/verification")
    assert sent and all(request.content == b"" for request in sent)
    assert not any("denetiminin gerekli" in str(httpx.URL(r.url)) for r in sent)
    assert not any("mailto" in r.headers["User-Agent"] for r in sent)


# --- Dönüşüm ----------------------------------------------------------------------------------


def converted(body: str, bibliography: str, style: CitationStyle, language: str = "tr"):
    result = audit(body, bibliography)
    output = convert(result.references, result.citations, style, language)
    lines = ["".join(text for text, _ in item.parts) for item in output.references]
    return output, lines, [citation.text for citation in output.citations]


def test_author_date_to_ieee():
    output, lines, texts = converted(
        "Yılmaz (2020b) ve (Işık, 2015, s. 3). (TÜİK, 2021; Yılmaz, 2020a, 2020b).",
        TURKISH,
        CitationStyle.IEEE,
    )
    assert texts == ["Yılmaz [1]", "[2, s. 3]", "[1], [3], [4]"]
    assert lines[1] == ("D. Işık, “Işığın kırılması,” Fizik Dergisi, c. 4, sy. 1, ss. 1–9, 2015.")
    assert [item.number for item in output.references] == [1, 2, 3, 4]


def test_ieee_to_apa_marks_what_is_missing():
    bibliography = (
        "[1] D. Çelik vd., “Bilgi & belge,” Bilgi Dergisi, 2023.\n"
        "[2] D. Çelik vd., “Arşiv,” Bilgi Dergisi, c. 2, ss. 3–4, 2023.\n"
        "[3] C. Cem ve A. Ak, “Yılsız çalışma,” Bilgi Dergisi, c. 3, ss. 5–6."
    )
    output, lines, texts = converted(
        "Bir [1, 2], iki [3], üç [8].", bibliography, CitationStyle.APA
    )
    assert texts == [
        "(Çelik vd., 2023a; Çelik vd., 2023b)",
        "(Cem ve Ak, [yıl eksik])",
        "[8]",
    ]
    assert output.citations[-1].converted is False
    # Türk alfabesinde C, Ç'den önce gelir.
    assert lines[0] == "Cem, C. ve Ak, A. ([yıl eksik]). Yılsız çalışma. Bilgi Dergisi, 3, 5–6."
    assert lines[1] == "Çelik, D. vd. (2023a). Bilgi & belge. Bilgi Dergisi."
    assert output.references[1].missing == [
        "yazarların tamamı",
        "cilt",
        "sayfa veya makale numarası",
    ]


def test_english_output():
    _, lines, texts = converted(
        "One [1].",
        "[1] A. Doe and B. Roe, “A title,” PeerJ, vol. 3, pp. 1–2, 2015.",
        CitationStyle.APA,
        "en",
    )
    assert texts == ["(Doe & Roe, 2015)"]
    assert lines == ["Doe, A., & Roe, B. (2015). A title. PeerJ, 3, 1–2."]


def test_unparsed_entry_is_returned_as_it_is():
    entry = "Düzensiz bir kayıt metni burada duruyor ama biçimi hiç belli değil"
    output, lines, _ = converted("Metin.", entry, CitationStyle.APA)
    assert lines == [entry]
    assert output.references[0].converted is False


def test_conversion_endpoint(client):
    document_id = upload(client, "temiz-tr.docx").json()["id"]
    url = f"/api/documents/{document_id}/conversion"
    body = client.get(url, params={"style": "ieee"}).json()
    assert [c["text"] for c in body["citations"]] == ["[1]", "[2]", "[3]", "Aczél vd. [4]"]
    # Ekran, yeni metni özgün kaydın yerinde gösterir.
    detail = client.get(f"/api/documents/{document_id}").json()
    first = body["references"][0]
    assert detail["text"][first["start"] : first["end"]].startswith("LeBlanc")
    assert any(part["italic"] for part in body["references"][0]["parts"])
    assert client.get(url, params={"style": "yok"}).status_code == 422


def test_parsing_stays_fast_on_hostile_text():
    started = time.perf_counter()
    audit("(" + "A. " * 4000 + "2020) " + "Yılmaz ve " * 3000, "A. B. " * 700 + "2020")
    assert time.perf_counter() - started < 3
