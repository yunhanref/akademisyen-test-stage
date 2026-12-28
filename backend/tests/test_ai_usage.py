"""YZ kullanım analizi. İnternete çıkmaz; ölçüm yalnızca belgenin metnine dayanır."""

import pytest
from test_rules import make_docx, upload

from app.analyzers.ai_usage import MIN_WORDS, Measures, SectionUsage, measure, windows

LETTERS = "abcçdefgğhıijklmnoöprsştuüvyz"


def word(number: int) -> str:
    """Birbirinden farklı uydurma sözcükler"""
    return "".join(LETTERS[number // 29**i % 29] for i in range(3)) + "mak"


def sentences(lengths: list[int], kinds: int, extra: str = "") -> str:
    """`kinds`: yinelenmeden önceki farklı sözcük sayısı"""
    parts, number = [], 0
    for length in lengths:
        words = [word((number + i) % kinds) for i in range(length)]
        number += length
        parts.append(f"{extra}{' '.join(words)}.".capitalize())
    return " ".join(parts)


VARIED = sentences([6, 30, 12, 40, 8, 22] * 4, 60)
UNIFORM = sentences([18] * 24, 5000, "bu bağlamda ")


def usage(client, *sections: tuple[str, str], language_text: str = "") -> dict:
    def build(document) -> None:
        document.add_paragraph("Uyku ve Başarı Üzerine Bir İnceleme", style="Title")
        for heading, text in sections:
            level = 2 if heading[:4].count(".") == 2 else 1
            document.add_heading(heading, level)
            document.add_paragraph(text)

    document_id = upload(client, make_docx(build))
    response = client.get(f"/api/documents/{document_id}/ai-usage")
    assert response.status_code == 200, response.text
    return {**response.json(), "text": client.get(f"/api/documents/{document_id}").json()["text"]}


TURKISH = "Bu çalışma uyku ile başarı arasındaki ilişkiyi inceler ve sonuçları tartışır."


def test_uniform_text_is_high_and_varied_text_is_low(client):
    result = usage(client, ("ÖZET", TURKISH), ("1. GİRİŞ", UNIFORM), ("2. TARTIŞMA", VARIED))
    first, second = result["sections"]
    assert (first["heading"], first["level"]) == ("1. GİRİŞ", "high")
    assert all(sign["flagged"] for sign in first["signs"])
    assert first["usual_length"] == [20, 20]
    assert (second["level"], second["phrases"]) == ("low", [])


def test_phrases_are_found_at_their_place(client):
    text = (
        UNIFORM.replace("Bu bağlamda", "BU BAĞLAMDA İyi", 1)
        + " Uyku önem  arz etmektedir ve bu iyi."
    )
    result = usage(client, ("ÖZET", TURKISH), ("1. GİRİŞ", text))
    phrases = {p["phrase"]: p["places"] for p in result["sections"][0]["phrases"]}
    assert (len(phrases["bu bağlamda"]), len(phrases["önem arz etmektedir"])) == (24, 1)
    place = phrases["bu bağlamda"][0]
    assert result["text"][place["start"] : place["end"]] == "BU BAĞLAMDA"


def test_short_section_gets_no_level(client):
    result = usage(client, ("ÖZET", TURKISH), ("1. GİRİŞ", UNIFORM), ("2. SONUÇ", TURKISH))
    short = result["sections"][1]
    assert (short["level"], short["signs"], short["phrases"]) == (None, [], [])
    assert short["words"] < MIN_WORDS == result["min_words"]


def test_subsections_are_measured_with_their_section(client):
    half = sentences([10] * 16, 5000)
    result = usage(client, ("ÖZET", TURKISH), ("1. GİRİŞ", half), ("1.1. Amaç", half))
    [section] = result["sections"]
    assert (section["heading"], section["words"]) == ("1. GİRİŞ", 320)


def test_quotes_citations_and_other_sections_are_not_counted(client):
    quote = "“" + " ".join(word(i) for i in range(40)) + "”"
    text = f"{quote} diye yazan araştırmacılar da vardır elbette (Kaya ve Demir, 2020)."
    result = usage(
        client, ("ÖZET", UNIFORM), ("1. GİRİŞ", text), ("KAYNAKÇA", UNIFORM), ("EKLER", UNIFORM)
    )
    [section] = result["sections"]
    assert section["words"] == 6


def test_other_languages_are_not_measured(client):
    english = (
        "This study examines the relation between sleep and the success of the students. " * 40
    )
    result = usage(client, ("ABSTRACT", english), ("1. INTRODUCTION", english))
    assert (result["supported"], result["sections"]) == (False, [])


@pytest.mark.parametrize(
    ("values", "level"),
    [
        ((0.5, 70, 5), "low"),
        ((0.2, 70, 5), "low"),
        ((0.2, 80, 5), "medium"),
        ((0.2, 80, 20), "high"),
        # Az çeşitlilik ve çok tekrar insan metninde de sıktır; dikkat çekmez.
        ((0.5, 40, 0), "low"),
    ],
)
def test_level_is_the_number_of_signs(values, level):
    assert SectionUsage(0, "Giriş", 400, Measures(*values)).level == level


def test_short_last_window_joins_the_previous_one():
    lines = [sentences([20], 50)] * 45
    assert [len(w) for w in windows(lines)] == [20, 25]
    assert measure(lines).variation == 0
