"""Bölüm adlarını tanıma. Türkçe ve İngilizce başlıkları ortak rollere eşler."""

import re
import unicodedata
from enum import StrEnum


class SectionRole(StrEnum):
    FRONT_MATTER = "front_matter"
    ABSTRACT = "abstract"
    ABSTRACT_EN = "abstract_en"
    KEYWORDS = "keywords"
    KEYWORDS_EN = "keywords_en"
    TOC = "toc"
    INTRODUCTION = "introduction"
    LITERATURE = "literature"
    METHOD = "method"
    RESULTS = "results"
    DISCUSSION = "discussion"
    CONCLUSION = "conclusion"
    ACKNOWLEDGEMENTS = "acknowledgements"
    REFERENCES = "references"
    APPENDIX = "appendix"


# Anahtarlar fold() uygulanmış hâldedir: küçük harf, Türkçe karakter ve noktalama yok.
_NAMES: dict[SectionRole, set[str]] = {
    SectionRole.ABSTRACT: {"ozet", "oz", "turkce ozet"},
    SectionRole.ABSTRACT_EN: {"abstract", "summary", "ingilizce ozet"},
    SectionRole.KEYWORDS: {
        "anahtar kelimeler",
        "anahtar kelime",
        "anahtar sozcukler",
        "anahtar sozcuk",
    },
    SectionRole.KEYWORDS_EN: {"keywords", "key words", "index terms"},
    SectionRole.TOC: {"icindekiler", "contents", "table of contents"},
    SectionRole.INTRODUCTION: {"giris", "introduction"},
    SectionRole.LITERATURE: {
        "literatur taramasi",
        "literatur",
        "alanyazin",
        "alan yazin",
        "ilgili calismalar",
        "kuramsal cerceve",
        "kavramsal cerceve",
        "genel bilgiler",
        "onceki calismalar",
        "literature review",
        "related work",
        "related works",
        "background",
        "theoretical framework",
    },
    SectionRole.METHOD: {
        "yontem",
        "yontemler",
        "metot",
        "metod",
        "metodoloji",
        "gerec ve yontem",
        "materyal ve yontem",
        "materyal ve metot",
        "arastirma yontemi",
        "arastirmanin yontemi",
        "method",
        "methods",
        "methodology",
        "materials and methods",
        "research method",
    },
    SectionRole.RESULTS: {
        "bulgular",
        "bulgu",
        "bulgular ve tartisma",
        "bulgular ve yorum",
        "sonuclar",
        "results",
        "findings",
        "results and discussion",
    },
    SectionRole.DISCUSSION: {"tartisma", "discussion"},
    SectionRole.CONCLUSION: {
        "sonuc",
        "sonuc ve oneriler",
        "sonuc ve tartisma",
        "tartisma ve sonuc",
        "tartisma sonuc ve oneriler",
        "sonuclar ve oneriler",
        "sonuc ve degerlendirme",
        "conclusion",
        "conclusions",
        "discussion and conclusion",
        "conclusion and future work",
        "conclusions and future work",
    },
    SectionRole.ACKNOWLEDGEMENTS: {
        "tesekkur",
        "on soz",
        "onsoz",
        "acknowledgements",
        "acknowledgments",
        "acknowledgement",
        "acknowledgment",
    },
    SectionRole.REFERENCES: {
        "kaynakca",
        "kaynaklar",
        "kaynaklar dizini",
        "yararlanilan kaynaklar",
        "references",
        "bibliography",
        "works cited",
    },
    SectionRole.APPENDIX: {"ek", "ekler", "appendix", "appendices"},
}
_ROLE_BY_NAME = {name: role for role, names in _NAMES.items() for name in names}

# "1.", "2.3", "IV.", "BÖLÜM 2:" gibi numaralar
_NUMBER = re.compile(
    r"^\s*(?:(?:bölüm|chapter|section)\s+)?(?:(\d+(?:\.\d+)*)\.?|([IVX]+)\.|([A-Z])\.)[\s:.–-]+",
    re.IGNORECASE,
)
# "EK A: Anket" başlıktır, "EK 1-b’de gösterilmiştir." değildir.
_APPENDIX = re.compile(
    r"^\s*(?:EK|Ek|APPENDIX|Appendix)\s+(?:[A-Z]|\d+)(?:[-.]\d+)?\s*(?:$|[.:–—-]\s+\S|(?=[A-ZÇĞİÖŞÜ]))"
)

# "Özet: Bu çalışmada..." veya "Abstract—We study..." gibi, metinle aynı satırdaki başlıklar
_RUN_IN = re.compile(
    r"^\s*(öz|özet|abstract|anahtar\s+(?:kelimeler|kelime|sözcükler|sözcük)|key\s?words|index\s+terms)"
    r"\s*(?:[:—–]|\.\s|-\s)\s*(?=\S)",
    re.IGNORECASE,
)


def fold(text: str) -> str:
    """Karşılaştırma için sadeleştirir: "GİRİŞ", "Giriş" ve "giris" aynı olur."""
    text = text.replace("İ", "i").replace("I", "i").replace("ı", "i").lower()
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w\s]", " ", text).split())


def strip_number(heading: str) -> str:
    return _NUMBER.sub("", heading, count=1)


def number_level(heading: str) -> int | None:
    """ "2.3 Veri" için 2, "1. Giriş" için 1, numarasız başlık için None."""
    match = _NUMBER.match(heading)
    # Noktasız sayıdan sonra küçük harf geliyorsa düz metindir: "12 punto boyutunda"
    if not match or re.match(r"\s*\d+\s+[^\W\d_]", heading) and heading[match.end()].islower():
        return None
    return match.group(1).count(".") + 1 if match.group(1) else 1


def find_role(heading: str) -> SectionRole | None:
    # Önce numarasız hâli denenir. "I" ile başlayan "Introduction" numara sanılmamalı.
    for candidate in (heading, strip_number(heading)):
        name = fold(candidate)
        if name in _ROLE_BY_NAME:
            return _ROLE_BY_NAME[name]
    if _APPENDIX.match(heading) and not heading.rstrip().endswith("."):
        return SectionRole.APPENDIX
    return None


def split_run_in(text: str) -> tuple[str, int] | None:
    """Satır içi başlığı ve asıl metnin başladığı konumu döndürür."""
    match = _RUN_IN.match(text)
    return (match.group(1), match.end()) if match else None
