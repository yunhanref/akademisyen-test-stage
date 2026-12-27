"""Bölüm adlarını tanıma. Türkçe ve İngilizce başlıkları ortak rollere eşler."""

import re
import unicodedata
from enum import StrEnum

from rapidfuzz.distance import OSA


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


# Kullanıcıya gösterilen adlar
ROLE_LABELS: dict[str, str] = {
    SectionRole.FRONT_MATTER: "Başlık ve kapak",
    SectionRole.ABSTRACT: "Özet",
    SectionRole.ABSTRACT_EN: "İngilizce özet",
    SectionRole.KEYWORDS: "Anahtar kelimeler",
    SectionRole.KEYWORDS_EN: "İngilizce anahtar kelimeler",
    SectionRole.TOC: "İçindekiler",
    SectionRole.INTRODUCTION: "Giriş",
    SectionRole.LITERATURE: "Literatür",
    SectionRole.METHOD: "Yöntem",
    SectionRole.RESULTS: "Bulgular",
    SectionRole.DISCUSSION: "Tartışma",
    SectionRole.CONCLUSION: "Sonuç",
    SectionRole.ACKNOWLEDGEMENTS: "Teşekkür / Ön söz",
    SectionRole.REFERENCES: "Kaynakça",
    SectionRole.APPENDIX: "Ekler",
}

# Doğru yazılışlar. Karşılaştırma fold() ile yapılır, büyük harf ve Türkçe karakter fark etmez.
_NAMES: dict[SectionRole, set[str]] = {
    SectionRole.ABSTRACT: {"Özet", "Öz", "Türkçe özet"},
    SectionRole.ABSTRACT_EN: {"Abstract", "Summary", "İngilizce özet"},
    SectionRole.KEYWORDS: {
        "Anahtar kelimeler",
        "Anahtar kelime",
        "Anahtar sözcükler",
        "Anahtar sözcük",
    },
    SectionRole.KEYWORDS_EN: {"Keywords", "Key words", "Index terms"},
    SectionRole.TOC: {"İçindekiler", "Contents", "Table of contents"},
    SectionRole.INTRODUCTION: {"Giriş", "Introduction"},
    SectionRole.LITERATURE: {
        "Literatür taraması",
        "Literatür",
        "Alanyazın",
        "Alan yazın",
        "İlgili çalışmalar",
        "Kuramsal çerçeve",
        "Kavramsal çerçeve",
        "Genel bilgiler",
        "Önceki çalışmalar",
        "Literature review",
        "Related work",
        "Related works",
        "Background",
        "Theoretical framework",
    },
    SectionRole.METHOD: {
        "Yöntem",
        "Yöntemler",
        "Metot",
        "Metod",
        "Metodoloji",
        "Gereç ve yöntem",
        "Materyal ve yöntem",
        "Materyal ve metot",
        "Araştırma yöntemi",
        "Araştırmanın yöntemi",
        "Method",
        "Methods",
        "Methodology",
        "Materials and methods",
        "Research method",
    },
    SectionRole.RESULTS: {
        "Bulgular",
        "Bulgu",
        "Bulgular ve tartışma",
        "Bulgular ve yorum",
        "Sonuçlar",
        "Results",
        "Findings",
        "Results and discussion",
    },
    SectionRole.DISCUSSION: {"Tartışma", "Discussion"},
    SectionRole.CONCLUSION: {
        "Sonuç",
        "Sonuç ve öneriler",
        "Sonuç ve tartışma",
        "Tartışma ve sonuç",
        "Tartışma sonuç ve öneriler",
        "Sonuçlar ve öneriler",
        "Sonuç ve değerlendirme",
        "Conclusion",
        "Conclusions",
        "Discussion and conclusion",
        "Conclusion and future work",
        "Conclusions and future work",
    },
    SectionRole.ACKNOWLEDGEMENTS: {
        "Teşekkür",
        "Ön söz",
        "Önsöz",
        "Acknowledgements",
        "Acknowledgments",
        "Acknowledgement",
        "Acknowledgment",
    },
    SectionRole.REFERENCES: {
        "Kaynakça",
        "Kaynaklar",
        "Kaynaklar dizini",
        "Yararlanilan kaynaklar",
        "References",
        "Bibliography",
        "Works cited",
    },
    SectionRole.APPENDIX: {"Ek", "Ekler", "Appendix", "Appendices"},
}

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


def _spelling(text: str) -> str:
    """fold() gibi sadeleştirir ama Türkçe karakterleri korur. ı ve i ayrılmaz."""
    text = unicodedata.normalize("NFC", text).replace("İ", "i").replace("I", "i").lower()
    return " ".join(re.sub(r"[^\w\s]", " ", text.replace("ı", "i")).split())


_ROLE_BY_NAME = {fold(name): role for role, names in _NAMES.items() for name in names}
_SPELLED = {fold(name): name for names in _NAMES.values() for name in names}


def strip_number(heading: str) -> str:
    return _NUMBER.sub("", heading, count=1)


def number_level(heading: str) -> int | None:
    """ "2.3 Veri" için 2, "1. Giriş" için 1, numarasız başlık için None."""
    match = _NUMBER.match(heading)
    # Noktasız sayıdan sonra küçük harf geliyorsa düz metindir: "12 punto boyutunda"
    if not match or re.match(r"\s*\d+\s+[^\W\d_]", heading) and heading[match.end()].islower():
        return None
    return match.group(1).count(".") + 1 if match.group(1) else 1


def heading_number(heading: str) -> tuple[int, ...] | None:
    """ "2.3 Veri" için (2, 3). Roma rakamı, harf ve yıl için None."""
    match = _NUMBER.match(heading)
    if not match or not match.group(1) or number_level(heading) is None:
        return None
    number = tuple(map(int, match.group(1).split(".")))
    return number if max(number) < 100 else None


def suggest_name(heading: str) -> str | None:
    """Başlık bilinen bir bölüm adının hatalı yazılışına benziyorsa doğrusunu döndürür."""
    candidates = (heading, strip_number(heading))
    for candidate in candidates:
        if name := _SPELLED.get(fold(candidate)):
            return None if _spelling(candidate) == _spelling(name) else name
    folded = fold(candidates[1])
    for known, name in sorted(_SPELLED.items()):
        # Kısa adlarda ve "Yöntemi", "Reference" gibi ek farkında benzerlik hata göstermez.
        if (
            len(known) >= 5
            and _ROLE_BY_NAME[known] != SectionRole.APPENDIX
            and not folded.startswith(known)
            and not known.startswith(folded)
            and OSA.distance(folded, known, score_cutoff=1) == 1
        ):
            return name
    return None


def find_role(heading: str) -> SectionRole | None:
    # Önce numarasız hâli denenir. "I" ile başlayan "Introduction" numara sanılmamalı.
    for candidate in (heading, strip_number(heading)):
        name = fold(candidate)
        if name in _ROLE_BY_NAME:
            return _ROLE_BY_NAME[name]
    if _APPENDIX.match(heading) and not heading.rstrip().endswith("."):
        return SectionRole.APPENDIX
    return None


def mentions_role(heading: str, role: str) -> bool:
    """ "Tartışma ve Sonuç" hem tartışma hem sonuç bölümü sayılır."""
    name = f" {fold(heading)} "
    # "Öz" ve "Ek" gibi kısa adlar "Öz geçmiş" içinde de geçer.
    return any(len(known) > 3 and f" {known} " in name for known in _names_of(role))


def _names_of(role: str) -> list[str]:
    return [name for name, owner in _ROLE_BY_NAME.items() if owner == role]


def split_run_in(text: str) -> tuple[str, int] | None:
    """Satır içi başlığı ve asıl metnin başladığı konumu döndürür."""
    match = _RUN_IN.match(text)
    return (match.group(1), match.end()) if match else None
