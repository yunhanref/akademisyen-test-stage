"""Belge yükleme, bölüm tespiti ve düzeltme. Örnek belgeler `samples/` klasöründedir."""

import io
import zipfile
from pathlib import Path

import docx
import pytest
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from sqlalchemy import create_engine, func, inspect, select, text

from app.db import create_schema
from app.documents.docx_reader import read_docx
from app.documents.headings import SectionRole, find_role, number_level, split_run_in
from app.documents.pdf_reader import _join_text
from app.documents.structure import detect_language, sentence_ranges, word_count
from app.models import Base, Segment

SAMPLES = Path(__file__).resolve().parents[2] / "samples"


def upload(client, name: str, data: bytes | None = None):
    content = (SAMPLES / name).read_bytes() if data is None else data
    return client.post("/api/documents", files={"file": (name, content)})


def outline(detail: dict) -> list[tuple[str | None, str | None]]:
    return [(section["role"], section["heading"]) for section in detail["sections"]]


FAULTY = [
    ("front_matter", None),
    ("abstract", "Özet"),
    ("keywords", "Anahtar Kelimeler"),
    ("introduction", "1. Giriş"),
    ("results", "2. Bulgular"),
    ("conclusion", "3. Sonuç"),
    ("references", "Kaynakça"),
]


@pytest.mark.parametrize("name", ["hatali-tr.docx", "hatali-tr.pdf"])
def test_word_and_pdf_give_the_same_sections(client, name):
    response = upload(client, name)
    assert response.status_code == 201
    detail = response.json()
    assert outline(detail) == FAULTY
    assert detail["language"] == "tr"
    assert detail["title"].startswith("Akademik Yazımda Üretken Yapay Zekâ")
    by_role = {section["role"]: section for section in detail["sections"]}
    assert by_role["abstract"]["word_count"] == 30
    entries = [detail["text"][p["start"] : p["end"]] for p in by_role["references"]["paragraphs"]]
    assert [entry[:3] for entry in entries] == ["[1]", "[2]", "[3]", "[4]", "[6]", "[7]"]


def test_subsections_count_towards_their_parent(client):
    sections = upload(client, "temiz-tr.docx").json()["sections"]
    counts = {s["heading"]: (s["level"], s["word_count"]) for s in sections}
    assert counts["2. YÖNTEM"] == (1, 29)
    assert counts["2.1. Çalışmaların Seçimi"] == (2, 20)
    assert next(s for s in sections if s["role"] == "abstract")["word_count"] >= 200


def test_two_column_pdf_is_read_column_by_column(client):
    detail = upload(client, "iki-sutun-en.pdf").json()
    assert detail["language"] == "en"
    assert detail["page_count"] == 2
    assert [role for role, _ in outline(detail)] == [
        "front_matter", "abstract", "keywords", "introduction", "method", "results",
        "conclusion", "references",
    ]  # fmt: skip
    text = detail["text"]
    assert "whereas the third requires interpretation and therefore a careful" in text
    assert "Sample Journal" not in text  # Sayfa üst bilgisi


@pytest.mark.parametrize(
    ("name", "data", "status", "message"),
    [
        ("taranmis.pdf", None, 422, "taranmış"),
        ("bozuk.docx", b"PK\x03\x04bozuk", 422, "açılamadı"),
        ("bozuk.pdf", b"%PDF-1.7 bozuk", 422, "açılamadı"),
        ("resim.docx", b"\x89PNG", 415, "Yalnızca Word"),
        ("bos.pdf", b"", 415, "Yalnızca Word"),
    ],
)
def test_unreadable_files_are_explained(client, name, data, status, message):
    response = upload(client, name, data)
    assert response.status_code == status
    assert message in response.json()["detail"]
    assert client.get("/api/documents").json() == []


def test_large_and_exploding_files_are_rejected(client, monkeypatch):
    monkeypatch.setattr("app.api.documents.MAX_FILE_SIZE", 1024 * 1024)
    assert upload(client, "b.pdf", b"%PDF-" + b"0" * 1024 * 1024).status_code == 413
    monkeypatch.setattr("app.documents.docx_reader.MAX_UNCOMPRESSED", 1000)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", b"0" * 2000)
    assert "büyük" in upload(client, "b.docx", buffer.getvalue()).json()["detail"]


def test_only_the_file_name_is_kept(client):
    data = (SAMPLES / "hatali-tr.docx").read_bytes()
    response = client.post("/api/documents", files={"file": ("C:\\Users\\x\\tez.docx", data)})
    assert response.json()["filename"] == "tez.docx"


# --- Düzeltme ve silme -------------------------------------------------------------------


def test_heading_can_be_removed_and_added_back(client):
    detail = upload(client, "hatali-tr.docx").json()
    url = f"/api/documents/{detail['id']}/sections"
    start = next(s["start"] for s in detail["sections"] if s["role"] == "results")

    removed = client.delete(f"{url}/{start}").json()
    assert "2. Bulgular" not in [heading for _, heading in outline(removed)]
    introduction = next(s for s in removed["sections"] if s["role"] == "introduction")
    assert start in [p["start"] for p in introduction["paragraphs"]]

    added = client.post(url, json={"start": start}).json()
    assert added["sections"] == detail["sections"]

    client.delete(f"{url}/{start}")
    nested = client.post(url, json={"start": start, "level": 2}).json()
    assert next(s for s in nested["sections"] if s["start"] == start)["level"] == 2


def test_inline_heading_returns_to_text_as_a_whole_line(client):
    detail = upload(client, "hatali-tr.docx").json()
    keywords = next(s for s in detail["sections"] if s["role"] == "keywords")
    removed = client.delete(f"/api/documents/{detail['id']}/sections/{keywords['start']}").json()
    last = next(s for s in removed["sections"] if s["role"] == "abstract")["paragraphs"][-1]
    assert detail["text"][last["start"] : last["end"]].startswith("Anahtar Kelimeler: yapay")


def test_role_change_is_saved_and_updates_sentences(client, session):
    detail = upload(client, "hatali-tr.docx").json()
    references = detail["sections"][-1]
    url = f"/api/documents/{detail['id']}"

    def sentences() -> int:
        query = select(func.count()).where(
            Segment.kind == "sentence", Segment.start >= references["start"]
        )
        return session.scalar(query)

    assert sentences() == 0  # Kaynakça cümlelere bölünmez.
    client.patch(f"{url}/sections/{references['start']}", json={"role": None})
    assert client.get(url).json()["sections"][-1]["role"] is None
    session.rollback()
    assert sentences() > 0
    bad = client.patch(f"{url}/sections/{references['start']}", json={"role": "uydurma"})
    assert bad.status_code == 422


@pytest.mark.parametrize("start", [-1, 3, 10**9])
def test_heading_must_be_a_whole_line(client, start):
    detail = upload(client, "hatali-tr.docx").json()
    response = client.post(f"/api/documents/{detail['id']}/sections", json={"start": start})
    assert response.status_code == 422


def test_ignored_line_leaves_the_counts_until_restored(client):
    detail = upload(client, "hatali-tr.pdf").json()
    url = f"/api/documents/{detail['id']}"
    start = detail["text"].index("Örnek Araştırmalar Dergisi")
    front = client.put(f"{url}/ignored/{start}").json()["sections"][0]
    assert front["word_count"] == detail["sections"][0]["word_count"] - 3
    assert [r["start"] for r in front["ignored"]] == [start]
    # Başka bir düzeltme yok saymayı bozmaz.
    results = detail["text"].index("2. Bulgular")
    changed = client.patch(f"{url}/sections/{results}", json={"role": "method"}).json()
    assert changed["sections"][0] == front
    restored = client.delete(f"{url}/ignored/{start}").json()
    assert restored["sections"][0] == detail["sections"][0]

    client.put(f"{url}/ignored/{start}")
    added = client.post(f"{url}/sections", json={"start": start}).json()
    assert all(section["ignored"] == [] for section in added["sections"])
    assert client.put(f"{url}/ignored/{results}").status_code == 422
    assert client.put(f"{url}/ignored/{start + 1}").status_code == 422


def test_pdf_keeps_the_order_of_lines_around_the_title(client):
    lines = upload(client, "hatali-tr.pdf").json()["text"].split("\n")
    assert lines[0] == "Örnek Araştırmalar Dergisi"
    assert lines[1].startswith("Akademik Yazımda Üretken")
    assert lines[2] == "Özet"


@pytest.mark.parametrize(
    ("name", "disposition"), [("hatali-tr.pdf", "inline"), ("hatali-tr.docx", "attachment")]
)
def test_original_file_is_returned_unchanged(client, name, disposition):
    data = (SAMPLES / name).read_bytes()
    document_id = upload(client, f"çalışma-{name}", data).json()["id"]
    response = client.get(f"/api/documents/{document_id}/file")
    assert response.content == data
    header = response.headers["content-disposition"]
    assert header.startswith(disposition)
    assert "%C3%A7al%C4%B1%C5%9Fma" in header
    client.delete(f"/api/documents/{document_id}")
    assert client.get(f"/api/documents/{document_id}/file").status_code == 404


def test_title_is_linked_to_its_line(client):
    detail = upload(client, "hatali-tr.pdf").json()
    found = detail["title_range"]
    assert detail["title_found"] is True
    assert detail["text"][found["start"] : found["end"]] == detail["title"]
    url = f"/api/documents/{detail['id']}"
    typed = client.patch(url, json={"title": "Elle yazılan ad"}).json()
    assert (typed["title_found"], typed["title_range"]) == (True, None)


def test_wrong_title_can_be_removed(client):
    detail = upload(client, "hatali-tr.pdf").json()
    url = f"/api/documents/{detail['id']}"
    cleared = client.delete(f"{url}/title").json()
    assert (cleared["title"], cleared["title_found"]) == ("hatali-tr", False)
    assert (cleared["title_range"], cleared["text"]) == (None, detail["text"])
    restored = client.patch(url, json={"title": detail["title"]}).json()
    assert restored["title_range"] == detail["title_range"]


def test_chosen_style_is_remembered(client):
    detail = upload(client, "hatali-tr.pdf").json()
    url = f"/api/documents/{detail['id']}"
    assert detail["text_view"] == "original"
    client.patch(url, json={"text_view": "apa"})
    client.patch(url, json={"title": "Yeni ad"})
    assert client.get(url).json()["text_view"] == "apa"
    assert client.patch(url, json={"text_view": "mla"}).status_code == 422


def test_upload_time_carries_its_time_zone(client):
    upload(client, "hatali-tr.docx")
    assert client.get("/api/documents").json()[0]["created_at"].endswith("Z")


def test_missing_title_is_reported(client):
    document = docx.Document()
    document.add_paragraph("Bu belgede ad için ayrı bir biçim kullanılmamıştır.")
    buffer = io.BytesIO()
    document.save(buffer)
    detail = upload(client, "odev.docx", buffer.getvalue()).json()
    assert (detail["title"], detail["title_found"]) == ("odev", False)


def test_consent_is_off_until_given(client):
    detail = upload(client, "hatali-tr.docx").json()
    assert detail["external_ai_consent"] is False
    url = f"/api/documents/{detail['id']}"
    assert client.patch(url, json={"external_ai_consent": True}).json()["external_ai_consent"]
    renamed = client.patch(url, json={"title": "Yeni ad"}).json()
    assert renamed["title"] == "Yeni ad"
    assert renamed["external_ai_consent"] is True


def test_deleted_document_leaves_nothing_behind(client, session, tmp_path):
    document_id = upload(client, "hatali-tr.docx").json()["id"]
    needle = "alışkanlıklarını".encode()
    assert needle in (tmp_path / "test.db").read_bytes()
    assert client.delete(f"/api/documents/{document_id}").status_code == 204
    assert client.get(f"/api/documents/{document_id}").status_code == 404
    for table in Base.metadata.sorted_tables:
        assert session.scalar(select(func.count()).select_from(table)) == 0, table.name
    assert needle not in (tmp_path / "test.db").read_bytes()


def test_other_host_names_are_refused(client):
    assert client.get("/api/documents", headers={"host": "kotu.example"}).status_code == 400


def test_new_columns_are_added_to_an_old_database(tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'eski.db').as_posix()}")
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE documents DROP COLUMN warnings"))
        connection.execute(text("ALTER TABLE segments DROP COLUMN level"))
        connection.execute(
            text(
                "INSERT INTO documents (title, filename, media_type, text, external_ai_consent,"
                " created_at) VALUES ('Eski', 'e', 'x', '', 0, '2026-12-27')"
            )
        )
    create_schema(engine, Base.metadata)
    assert "level" in {c["name"] for c in inspect(engine).get_columns("segments")}
    with engine.connect() as connection:
        assert connection.execute(text("SELECT title, warnings FROM documents")).one() == (
            "Eski",
            "[]",
        )
    engine.dispose()


# --- Word'e özgü durumlar ------------------------------------------------------------------


def test_word_reads_reference_manager_text_and_reports_omissions():
    document = docx.Document()
    paragraph = document.add_paragraph("Öğrenme artmıştır ")
    paragraph._p.append(
        parse_xml(
            f"<w:sdt {nsdecls('w')}><w:sdtContent><w:r><w:t>(Yılmaz, 2020)</w:t></w:r>"
            "</w:sdtContent></w:sdt>"
        )
    )
    paragraph._p.append(
        parse_xml(
            f'<w:del {nsdecls("w")} w:id="1" w:author="a"><w:r><w:delText>silinen</w:delText>'
            "</w:r></w:del>"
        )
    )
    table = document.add_table(1, 2)
    table.cell(0, 0).text, table.cell(0, 1).text = "Grup", "Ortalama"
    buffer = io.BytesIO()
    document.save(buffer)
    parsed = read_docx(buffer.getvalue())
    assert [b.text for b in parsed.blocks] == [
        "Öğrenme artmıştır (Yılmaz, 2020)",
        "Grup | Ortalama",
    ]
    assert any("izlenen değişiklikler" in warning for warning in parsed.warnings)


# --- Metin kuralları -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("heading", "role"),
    [
        ("GİRİŞ", SectionRole.INTRODUCTION),
        ("1. Giriş", SectionRole.INTRODUCTION),
        ("I. INTRODUCTION", SectionRole.INTRODUCTION),
        ("Introduction", SectionRole.INTRODUCTION),
        ("BÖLÜM 3: YÖNTEM", SectionRole.METHOD),
        ("ÖZET", SectionRole.ABSTRACT),
        ("Kaynakça", SectionRole.REFERENCES),
        ("EK A: Anket", SectionRole.APPENDIX),
        ("EK 1", SectionRole.APPENDIX),
        ("EK 1-b’ de gösterilmiştir.", None),
        ("EK 3-a ve EK 3-b’de verilen örneğe uygun biçimde yazılır", None),
        ("Eğitimde Yöntem Sorunları", None),
    ],
)
def test_heading_roles(heading, role):
    assert find_role(heading) == role


def test_heading_numbers():
    assert [number_level(h) for h in ("2.3.1 Veri", "4. Sonuç", "Sonuç")] == [3, 1, None]
    assert number_level("3 Proposed Method") == 1
    assert number_level("12 punto boyutunda yazı") is None


def test_inline_headings():
    assert split_run_in("Öz: Bu çalışma") == ("Öz", 4)
    assert split_run_in("Abstract—We study") == ("Abstract", 9)
    assert split_run_in("Özet olarak bu çalışma") is None


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("Yılmaz vd. (2020) bunu buldu. Sonuç aynıdır.", 2),
        ("A. Örnek ve Dr. Deneme yazdı. Tarih 2020. Devam etti.", 3),
        ("Oran %25,4 idi. “Neden?” diye soruldu.", 2),
        ("Çalışma 3. bölümde anlatılır.", 1),
    ],
)
def test_sentence_boundaries(value, expected):
    ranges = sentence_ranges(value)
    assert len(ranges) == expected, [value[a:b] for a, b in ranges]
    assert " ".join(value[a:b] for a, b in ranges) == value


def test_word_count_and_language():
    assert word_count("Türkiye’nin 2020–2021 verisi – yeni .") == 4
    assert detect_language("Bu çalışma ve bir yöntem ile daha çok veri için") == "tr"
    assert detect_language("Merhaba dünya") is None


def test_pdf_line_joining():
    assert _join_text("araştır-", "macılar") == "araştırmacılar"
    assert _join_text("https://doi.org/10.1000/", "abc") == "https://doi.org/10.1000/abc"
    assert _join_text("GPT-", "4 modeli") == "GPT-4 modeli"
