"""Yayımlanmış kılavuzlardan hazırlanmış örnek kurum profilleri.

Her kural kılavuzun metninden alındı; dayanağı PDF sayfa numarasıyla yazılıdır. Kılavuzda
belirtilmeyen değer eklenmez.
"""

from typing import Any

from .rules import RuleType as T


def _rule(
    name: str,
    rule_type: T,
    params: dict[str, Any],
    clause: str,
    scope: str | None = None,
    severity: str = "medium",
) -> dict[str, Any]:
    return {
        "name": name,
        "rule_type": rule_type,
        "params": params,
        "scope": scope,
        "severity": severity,
        "source_clause": clause,
        "is_active": True,
    }


_FONT = "Times New Roman"

PRESETS: dict[str, dict[str, Any]] = {
    "baskent-fbe": {
        "name": "Başkent Ü. Fen Bilimleri Enstitüsü",
        "description": "2024 tarihli tez kılavuzundan hazırlandı. Kurumun resmî profili değildir; "
        "kılavuzun güncel hâlini kontrol edin. "
        "https://fbe.baskent.edu.tr/kw/upload/910/dosyalar/tez-klavuzu-1-1.pdf",
        "rules": [
            _rule("Özet uzunluğu", T.WORD_COUNT, {"max": 400}, "PDF s. 9: Özet 400 kelimeyi "
                  "geçmemelidir.", "abstract"),
            _rule("Anahtar kelime sayısı", T.ITEM_COUNT, {"max": 5},
                  "PDF s. 9: En fazla 5 anahtar kelime.", "keywords"),
            _rule("Zorunlu bölümler", T.REQUIRED_SECTIONS,
                  {"sections": ["abstract", "abstract_en", "toc", "introduction", "conclusion",
                                "references"]},
                  "PDF s. 5 ve 12: “isteniyorsa” ve “varsa” denmeyen bölümler.", severity="high"),
            _rule("Bölüm sırası", T.SECTION_ORDER,
                  {"sections": ["abstract", "abstract_en", "toc", "introduction", "conclusion",
                                "references", "appendix"]},
                  "PDF s. 5: Tez sayfalarının dizilimi."),
            _rule("Atıf biçimi", T.CITATION_STYLE, {"style": "ieee"},
                  "PDF s. 14: IEEE dışındaki kaynak gösterme biçimleri kullanılmaz.",
                  severity="high"),
            _rule("1. düzey başlık yazımı", T.HEADING_FORMAT,
                  {"level": 1, "case": "upper", "no_final_punctuation": True},
                  "PDF s. 12: Birinci derece başlıklar büyük harf; başlıktan sonra “:” olmaz."),
            _rule("2. düzey başlık yazımı", T.HEADING_FORMAT, {"level": 2, "case": "title"},
                  "PDF s. 12: Her sözcüğün ilk harfi büyük."),
            _rule("Ana metin biçimi", T.PARAGRAPH_FORMAT,
                  {"target": "body", "font": _FONT, "size": 12, "line_spacing": 1.5,
                   "alignment": "justify"},
                  "PDF s. 3–4: Times New Roman 12 punto, 1,5 satır aralığı, iki yana yaslı."),
            _rule("1. düzey başlık biçimi", T.PARAGRAPH_FORMAT,
                  {"target": "heading1", "font": _FONT, "size": 14, "alignment": "center",
                   "bold": True},
                  "PDF s. 12: Koyu, 14 punto, ortalı."),
            _rule("2. düzey başlık biçimi", T.PARAGRAPH_FORMAT,
                  {"target": "heading2", "size": 12, "alignment": "left", "bold": True},
                  "PDF s. 12: Koyu, 12 punto, sol kenara yaslı."),
            _rule("Kenar boşlukları", T.PAGE_MARGINS,
                  {"left": 3, "right": 2.5, "top": 2.5, "bottom": 2.5},
                  "PDF s. 3: Sol 3 cm; alt, üst ve sağ 2,5 cm."),
        ],
    },
    "topkapi": {
        "name": "İstanbul Topkapı Üniversitesi",
        "description": "15.05.2025 tarihli tez ve proje yazım kılavuzundan hazırlandı. Kurumun "
        "resmî profili değildir; kılavuzun güncel hâlini kontrol edin. "
        "https://www.topkapi.edu.tr/resources/files/enstitu/dosyalar/"
        "TezVeProjeYazimKilavuzu15.05.2025.pdf",
        "rules": [
            _rule("Türkçe özet uzunluğu", T.WORD_COUNT, {"min": 200},
                  "PDF s. 4: Özetlerin her biri en az 200 kelime.", "abstract"),
            _rule("İngilizce özet uzunluğu", T.WORD_COUNT, {"min": 200},
                  "PDF s. 4: Özetlerin her biri en az 200 kelime.", "abstract_en"),
            _rule("Zorunlu bölümler", T.REQUIRED_SECTIONS,
                  {"sections": ["acknowledgements", "toc", "abstract", "abstract_en",
                                "introduction", "conclusion", "references", "Özgeçmiş"]},
                  "PDF s. 3: Tablodaki bölümler eksiksiz yer alır.", severity="high"),
            _rule("Bölüm sırası", T.SECTION_ORDER,
                  {"sections": ["acknowledgements", "toc", "abstract", "abstract_en",
                                "introduction", "conclusion", "references", "appendix",
                                "Özgeçmiş"]},
                  "PDF s. 3: Bilgilerin sunuş sırası."),
            _rule("Atıf biçimi", T.CITATION_STYLE, {"style": "apa"},
                  "PDF s. 11: APA'nın güncel sürümü. Enstitü izniyle başka stil kullanılabilir.",
                  severity="high"),
            _rule("1. düzey başlık yazımı", T.HEADING_FORMAT,
                  {"level": 1, "case": "upper", "no_final_punctuation": True},
                  "PDF s. 6 ve 11: Tümü büyük harf, sonunda noktalama yok."),
            _rule("2. düzey başlık yazımı", T.HEADING_FORMAT,
                  {"level": 2, "case": "title", "no_final_punctuation": True},
                  "PDF s. 6 ve 11: Kelimelerin ilk harfi büyük, sonunda noktalama yok."),
            _rule("Ana metin biçimi", T.PARAGRAPH_FORMAT,
                  {"target": "body", "font": _FONT, "size": 12, "line_spacing": 1.5,
                   "alignment": "justify"},
                  "PDF s. 5: Times New Roman 12 punto, 1,5 satır aralığı, iki yana yaslı."),
            _rule("1. düzey başlık biçimi", T.PARAGRAPH_FORMAT,
                  {"target": "heading1", "font": _FONT, "size": 12, "bold": True},
                  "PDF s. 5–6: Times New Roman 12 punto, koyu."),
            _rule("Kaynakça biçimi", T.PARAGRAPH_FORMAT,
                  {"target": "body", "font": _FONT, "size": 12, "line_spacing": 1,
                   "alignment": "justify"},
                  "PDF s. 12: Times New Roman 12 punto, 1 satır aralığı, iki yana yaslı.",
                  "references"),
            _rule("Kenar boşlukları", T.PAGE_MARGINS,
                  {"left": 4, "right": 2.5, "top": 2.5, "bottom": 2.5},
                  "PDF s. 6: Sol 4 cm; sağ, üst ve alt 2,5 cm."),
        ],
    },
}  # fmt: skip
