"""Bölüm başlığı denetimi: yazım, numara ve düzey."""

import io

import docx
import pytest

from app.analyzers.headings import audit_headings
from app.documents.headings import find_role, heading_number, suggest_name
from app.models import Segment, SegmentKind


def audit(*headings: str | tuple[str, int], check_levels: bool = False) -> list[tuple[str, str]]:
    segments, start = [], 0
    for item in headings:
        heading, level = item if isinstance(item, tuple) else (item, 1)
        role = find_role(heading)
        end = start + len(heading)
        segments.append(
            Segment(
                kind=SegmentKind.SECTION, heading=heading, role=role, level=level, start=start,
                end=end,
            )
        )  # fmt: skip
        start = end + 1
    return [(f.code, f.message) for f in audit_headings(segments, check_levels=check_levels)]


@pytest.mark.parametrize(
    ("heading", "expected"),
    [
        ("Girş", "Giriş"),
        ("1. Girşi", "Giriş"),
        ("GİRİŞ", None),
        ("Giris", "Giriş"),
        ("2. YONTEM", "Yöntem"),
        ("Kaynkaça", "Kaynakça"),
        ("Anahtar Kelmeler", "Anahtar kelimeler"),
        ("Refrences", "References"),
        ("INTRODUCTION", None),
        # Doğru yazılmış yakın sözcükler
        ("Yönetim", None),
        ("Araştırmanın Yöntemi", None),
        ("Yöntemi", None),
        ("Reference", None),
        ("Evler", None),
        ("Özel", None),
        ("EK A: Anket", None),
    ],
)
def test_misspelled_names(heading, expected):
    assert suggest_name(heading) == expected


def test_similar_word_is_not_an_error_when_the_section_exists():
    assert audit("Kiriş") != []
    assert audit("Giriş", "Kiriş") == []


@pytest.mark.parametrize(
    ("heading", "number"),
    [
        ("2.3 Veri", (2, 3)),
        ("BÖLÜM 2: Yöntem", (2,)),
        ("IV. Sonuç", None),
        ("2020 Yılı Verileri", None),
        ("12 punto boyutunda", None),
        ("Yöntem", None),
    ],
)
def test_heading_number(heading, number):
    assert heading_number(heading) == number


@pytest.mark.parametrize(
    "headings",
    [
        ("1. Giriş", "2. Yöntem", "2.1 Veri", "2.2 Araç", "3. Sonuç"),
        ("Giriş", "2. Yöntem", "3. Sonuç"),
        ("BÖLÜM 1 GİRİŞ", "1.1 Amaç", "BÖLÜM 2 YÖNTEM", "2.1 Veri"),
        ("BÖLÜM 1 GİRİŞ", "1. Amaç", "2. Önem", "BÖLÜM 2 YÖNTEM", "1. Veri"),
        ("1. Giriş", "12 Eylül Dönemi", "2. Sonuç"),
        ("1. Giriş", "2. Sonuç", "Kaynakça", "1. Anket soruları", "5. Son soru"),
    ],
)
def test_ordinary_numbering_is_accepted(headings):
    assert audit(*headings) == []


@pytest.mark.parametrize(
    ("headings", "message"),
    [
        (("1. Giriş", "3. Sonuç"), "“3. Sonuç” başlığından önce 2 numaralı başlık yok."),
        (("1. Giriş", "4. Sonuç"), "“4. Sonuç” başlığından önce 2–3 numaralı başlık yok."),
        (("1. Giriş", "1. Sonuç"), "“1. Sonuç” ile “1. Giriş” aynı numarayı taşıyor."),
        (("1. Giriş", "1.2 Amaç"), "“1.2 Amaç” başlığından önce 1.1 numaralı başlık yok."),
        (("1. Giriş", "2.1 Veri"), "“2.1 Veri” başlığından önce 2 numaralı başlık yok."),
        (
            ("1. Giriş", "3. Bulgular", "2. Yöntem"),
            "“3. Bulgular” başlığının numarası sırayı bozuyor.",
        ),
    ],
)
def test_numbering_errors(headings, message):
    assert audit(*headings) == [("heading_number", message)]


def test_skipped_level_is_reported_only_for_word():
    headings = (("Yöntem", 1), ("Veri", 3))
    message = "“Veri” 3. düzey başlık, ama üstünde 2. düzey başlık yok."
    assert audit(*headings, check_levels=True) == [("heading_level", message)]
    assert audit(*headings) == []


def test_findings_point_to_the_heading_without_a_bibliography(client):
    document = docx.Document()
    document.add_heading("1. Girş", 1)
    document.add_paragraph("Bu bölüm kısa bir metindir.")
    document.add_heading("3. Sonuç", 1)
    buffer = io.BytesIO()
    document.save(buffer)
    detail = client.post("/api/documents", files={"file": ("odev.docx", buffer.getvalue())}).json()
    found = [
        (f["code"], detail["text"][f["start"] : f["end"]]) for f in detail["audit"]["findings"]
    ]
    assert found == [("heading_misspelled", "1. Girş"), ("heading_number", "3. Sonuç")]
    # Başlığı normal metin yapınca bulgu da kalkar.
    start = detail["sections"][-1]["start"]
    changed = client.delete(f"/api/documents/{detail['id']}/sections/{start}").json()
    assert [f["code"] for f in changed["audit"]["findings"]] == ["heading_misspelled"]
