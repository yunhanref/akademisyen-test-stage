"""YZ kullanım analizi: yazım biçiminin yapay zekâ metnine benzerliği.

Yalnızca sayma ve basit istatistik kullanır; metin hiçbir yere gönderilmez ve sonuç hep aynıdır.
Sonuç bir tahmindir, metni kimin yazdığını göstermez.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from statistics import mean, pstdev, quantiles

from ..documents.headings import SectionRole
from ..models import Segment, SegmentKind
from .rules import RuleContext

MIN_WORDS = 300
# Ölçümler bu uzunluktaki parçalarda yapılıp ortalanır; sınırlar da böyle belirlendi.
_WINDOW = 400
_VARIETY_WORDS = 100

# Altı insan yazısı Türkçe makalenin (2020-2021) parçalarından; her sınırı onda biri aşar.
# Yöntem ve sınırlılıklar: docs/04-veri-ve-yz.md
MIN_VARIATION = 0.41
MAX_VARIETY = 76
MAX_PHRASES = 12.5

# Kısaltılmış yazılanlar ekleriyle birlikte bulunur. Konuya bağlı terimler listede yoktur.
_PHRASES = (
    "bu bağlamda",
    "bu doğrultuda",
    "bu çerçevede",
    "bu noktada",
    "bu açıdan",
    "önemli bir rol",
    "önemli bir yer",
    "kritik bir",
    "büyük önem",
    "önem arz et",
    "önem taşı",
    "gün geçtikçe",
    "giderek art",
    "günümüzde",
    "göz önünde bulundur",
    "göz ardı",
    "söz konusu",
    "ortaya koy",
    "bununla birlikte",
    "bunun yanı sıra",
    "öte yandan",
    "diğer yandan",
    "sonuç olarak",
    "katkı sağla",
    "katkı sun",
    "kaçınılmaz",
    "vazgeçilmez",
    "temel taş",
    "kapsamlı bir",
    "bütüncül",
    "çok boyutlu",
    "çok yönlü",
    "aynı zamanda",
    "ışığında",
    "zemin hazırla",
    "derinlemesine",
)
_PHRASE = re.compile(r"\b(?:" + "|".join(p.replace(" ", r"\s+") for p in _PHRASES) + r")\w*")
_WORD = re.compile(r"[^\W\d_]+")
_CITATION = re.compile(r"\([^()]*\d{4}[^()]*\)|\[[\d,;\s–—-]+\]")
_QUOTE = re.compile(r"“[^”]*”|«[^»]*»|\"[^\"\n]*\"")
# Bundan kısa tırnaklı söz alıntı değil, vurgudur.
_QUOTE_WORDS = 5

_SKIPPED = {
    SectionRole.FRONT_MATTER,
    SectionRole.ABSTRACT,
    SectionRole.ABSTRACT_EN,
    SectionRole.KEYWORDS,
    SectionRole.KEYWORDS_EN,
    SectionRole.TOC,
    SectionRole.ACKNOWLEDGEMENTS,
    SectionRole.REFERENCES,
    SectionRole.APPENDIX,
}


@dataclass
class Measures:
    # Cümle uzunluklarının standart sapması / ortalaması
    variation: float
    # 100 kelimedeki farklı kelime sayısı
    variety: float
    # 1000 kelimedeki kalıp ifade sayısı
    phrases: float


@dataclass
class SectionUsage:
    start: int
    heading: str
    # Ölçülen kelime; kısa cümleler ve alıntılar sayılmaz.
    words: int
    # Metin kısaysa boştur, düzey üretilmez.
    measures: Measures | None = None
    # Cümlelerin yarısının bulunduğu kelime aralığı
    usual_length: tuple[int, int] = (0, 0)
    # Kalıp ifade → metindeki yerleri
    places: dict[str, list[tuple[int, int]]] = field(default_factory=dict)

    @property
    def signs(self) -> dict[str, bool]:
        m = self.measures
        if m is None:
            return {}
        return {
            "variation": m.variation < MIN_VARIATION,
            "variety": m.variety > MAX_VARIETY,
            "phrases": m.phrases > MAX_PHRASES,
        }

    @property
    def level(self) -> str | None:
        if self.measures is None:
            return None
        return ("low", "low", "medium", "high")[sum(self.signs.values())]


def measure_usage(context: RuleContext) -> list[SectionUsage]:
    """Ana bölümler, alt bölümleriyle birlikte. Yalnızca Türkçe belgeler için anlamlıdır."""
    text = _without_quotes(context.text)
    sentences = [s for s in context.segments if s.kind == SegmentKind.SENTENCE]
    found = []
    for sections in _main_sections(context):
        start, end = sections[0].start, sections[-1].end
        inside = [
            (s.start, s.end)
            for s in sentences
            if start <= s.start < end and usable(text[s.start : s.end])
        ]
        parts = [text[a:b] for a, b in inside]
        usage = SectionUsage(
            start=start,
            heading=(sections[0].heading or "").strip(),
            words=sum(len(_words(part)) for part in parts),
        )
        if usage.words >= MIN_WORDS:
            usage.measures = measure(parts)
            lengths = [len(_words(part)) for part in parts]
            low, _, high = quantiles(lengths, n=4, method="inclusive")
            usage.usual_length = (round(low), round(high))
            for a, b in inside:
                for match in _PHRASE.finditer(_lower(text[a:b])):
                    key = " ".join(match[0].split())
                    usage.places.setdefault(key, []).append((a + match.start(), a + match.end()))
        found.append(usage)
    return found


def usable(sentence: str) -> bool:
    """Liste ve tablo kırıntıları ile yanlış bölünmüş uzun parçalar ölçülmez."""
    digits = sum(c.isdigit() for c in sentence)
    return 5 <= len(_words(sentence)) <= 80 and digits <= len(sentence) * 0.12


def measure(sentences: list[str]) -> Measures:
    parts = [_measure_window(window) for window in windows(sentences)]
    return Measures(
        variation=mean(part.variation for part in parts),
        variety=mean(part.variety for part in parts),
        phrases=mean(part.phrases for part in parts),
    )


def windows(sentences: list[str]) -> list[list[str]]:
    """Yaklaşık 400 kelimelik parçalar; kısa kalan son parça öncekine eklenir."""
    found: list[list[str]] = [[]]
    size = 0
    for sentence in sentences:
        if size >= _WINDOW:
            found.append([])
            size = 0
        found[-1].append(sentence)
        size += len(_words(sentence))
    if len(found) > 1 and size < MIN_WORDS:
        found[-2:] = [found[-2] + found[-1]]
    return found


def _measure_window(sentences: list[str]) -> Measures:
    groups = [_words(sentence) for sentence in sentences]
    lengths = [len(group) for group in groups]
    # Türkçe ekler çeşitliliği yapay olarak artırmasın diye sözcüğün başı karşılaştırılır.
    stems = [word[:5] for group in groups for word in group]
    spans = range(0, max(1, len(stems) - _VARIETY_WORDS + 1), 10)
    count = sum(len(_PHRASE.findall(_lower(sentence))) for sentence in sentences)
    return Measures(
        variation=pstdev(lengths) / mean(lengths),
        variety=mean(len(set(stems[i : i + _VARIETY_WORDS])) for i in spans),
        phrases=count / len(stems) * 1000,
    )


def _words(text: str) -> list[str]:
    return _WORD.findall(_lower(_CITATION.sub(" ", text)))


def _lower(text: str) -> str:
    """Uzunluğu değiştirmez; konumlar kaymaz."""
    return text.replace("İ", "i").replace("I", "ı").lower()


def _without_quotes(text: str) -> str:
    """Doğrudan alıntı yazarın kendi cümlesi değildir; yerine aynı uzunlukta boşluk konur."""

    def blank(match: re.Match[str]) -> str:
        return " " * len(match[0]) if len(_WORD.findall(match[0])) >= _QUOTE_WORDS else match[0]

    return _QUOTE.sub(blank, text)


def _main_sections(context: RuleContext) -> Iterator[list[Segment]]:
    group: list[Segment] = []
    skipped: int | None = None
    for section in context.sections:
        level = section.level or 1
        # Bölümün alt bölümleri onunla birlikte ölçülür veya atlanır.
        if skipped is not None and level > skipped:
            continue
        skipped = None
        if group and level > (group[0].level or 1) and section.role not in _SKIPPED:
            group.append(section)
            continue
        if group:
            yield group
            group = []
        if section.role in _SKIPPED:
            skipped = level
        elif section.heading and section.heading.strip() != context.title.strip():
            group = [section]
    if group:
        yield group
