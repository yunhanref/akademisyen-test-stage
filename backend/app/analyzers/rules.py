"""Kurumların tanımladığı kural türleri ve denetimi.

Kural bir tür ile parametrelerinden oluşur ve veritabanında durur. Yeni kurum veya kural kod
gerektirmez; yalnızca yeni bir *tür* gerektirir. Ölçülemeyen kural hiçbir zaman "geçti" sayılmaz.
"""

import re
import time
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cached_property
from typing import Any, Literal

import regex
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from ..ai.rule_check import RuleAnswer, fingerprint
from ..documents.docx_format import Formatting, ParagraphFormat
from ..documents.headings import (
    ROLE_LABELS,
    SectionRole,
    fold,
    mentions_role,
    strip_number,
)
from ..documents.structure import word_count
from ..models import Rule, Segment, SegmentKind
from .citations import AUTHOR_DATE, NUMERIC, Citation
from .references import FIELD_LABELS, ParsedReference

MAX_PLACES = 20
# Kurumun yazdığı desen metni kilitlemesin.
_PATTERN_TIMEOUT = 1.0


class RuleType(StrEnum):
    WORD_COUNT = "word_count"
    ITEM_COUNT = "item_count"
    REQUIRED_SECTIONS = "required_sections"
    SECTION_ORDER = "section_order"
    HEADING_FORMAT = "heading_format"
    CITATION_STYLE = "citation_style"
    REFERENCE_FIELDS = "reference_fields"
    TEXT_PATTERN = "text_pattern"
    PARAGRAPH_FORMAT = "paragraph_format"
    PAGE_MARGINS = "page_margins"
    AI_CHECK = "ai_check"


class RuleStatus(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    NOT_CHECKED = "not_checked"


@dataclass
class Outcome:
    status: RuleStatus
    message: str
    # Sorunun metindeki yerleri; eksik bölüm gibi durumlarda boştur.
    places: list[tuple[int, int]] = field(default_factory=list)
    details: list[str] = field(default_factory=list)
    # Kullanıcı isterse yapay zekâya sorulabilir
    needs_ai: bool = False


@dataclass
class RequiredSection:
    # Bölüm türü veya kurumun yazdığı başlık
    section: str
    start: int | None


def _passed(message: str) -> Outcome:
    return Outcome(RuleStatus.PASSED, message)


def _failed(
    message: str, places: Iterable[tuple[int, int]] = (), details: Iterable[str] = ()
) -> Outcome:
    return Outcome(
        RuleStatus.FAILED, message, list(places)[:MAX_PLACES], list(details)[:MAX_PLACES]
    )


def _not_checked(message: str) -> Outcome:
    return Outcome(RuleStatus.NOT_CHECKED, message)


@dataclass
class RuleContext:
    """Bir belgenin kurallar için hazırlanmış hâli. Biçim yalnızca gerekirse ölçülür."""

    text: str
    title: str
    segments: list[Segment]
    citations: list[Citation]
    references: list[ParsedReference]
    # Word değilse None
    measure: Callable[[], Formatting | None] | None = None
    # Kayıtlı yapay zekâ yanıtları, parmak izine göre
    ai_answers: dict[str, dict[str, Any]] = field(default_factory=dict)

    @cached_property
    def formatting(self) -> Formatting | None:
        return self.measure() if self.measure else None

    @cached_property
    def sections(self) -> list[Segment]:
        return [s for s in self.segments if s.kind == SegmentKind.SECTION]

    def headings(self, level: int) -> list[Segment]:
        """Kendi satırındaki bölüm başlıkları; belgenin adı bölüm başlığı sayılmaz."""
        return [
            s
            for s in self.sections
            if s.heading
            and (s.level or 1) == level
            and s.heading.strip() != self.title.strip()
            # "Anahtar Kelimeler: ..." satır içi başlıktır.
            and self.text[s.start + len(s.heading) :][:1] in ("", "\n")
        ]

    def heading_range(self, section: Segment) -> tuple[int, int]:
        return section.start, section.start + len(section.heading or "")

    def paragraphs(self, role: str | None) -> list[tuple[int, int]] | None:
        """Bölümün alt bölümleriyle birlikte paragrafları. Bölüm yoksa None.

        Rol verilmezse kaynakça ve içindekiler dışındaki bütün metin.
        """
        if role is None:
            skipped = {SectionRole.REFERENCES, SectionRole.TOC}
            return [
                (p.start, p.end) for s in self.sections if s.role not in skipped for p in s.children
            ]
        found = self.with_subsections(role)
        return [(p.start, p.end) for s in found for p in s.children] if found else None

    def with_subsections(self, role: str) -> list[Segment]:
        """Bölüm ve alt bölümleri. Bölüm yoksa boş liste."""
        index = next((i for i, s in enumerate(self.sections) if s.role == role), None)
        return [] if index is None else self.subtree(index)

    def subtree(self, index: int) -> list[Segment]:
        """`sections` içindeki bölüm ve alt bölümleri."""
        first = self.sections[index]
        found = [first]
        for section in self.sections[index + 1 :]:
            if (section.level or 1) <= (first.level or 1):
                break
            found.append(section)
        return found

    def format_at(self, position: int) -> ParagraphFormat | None:
        if self.formatting is None:
            return None
        return self.formatting.paragraphs.get(self.text.rfind("\n", 0, position) + 1)


# --- Kural türleri --------------------------------------------------------------------------


class _Params(BaseModel):
    model_config = ConfigDict(extra="forbid")

    def topic(self, scope: str | None) -> str:
        """Kuralın değerden bağımsız konusu; iki kurumun kuralları bununla eşleştirilir."""
        raise NotImplementedError

    def describe(self, scope: str | None) -> str:
        raise NotImplementedError

    def check(self, context: RuleContext, scope: str | None) -> Outcome:
        raise NotImplementedError


def _name(scope: str | None) -> str:
    return ROLE_LABELS[scope] if scope else "Belge"


def _no_section(scope: str) -> Outcome:
    return _not_checked(f"“{_name(scope)}” bölümü bulunamadığı için denetlenemedi.")


def _number(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".").replace(".", ",")


class _Limits(_Params):
    min: int | None = Field(default=None, ge=0)
    max: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _check_limits(self):
        if self.min is None and self.max is None:
            raise ValueError("En az veya en fazla değerlerinden birini girin.")
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("En az değeri, en fazla değerinden büyük olamaz.")
        return self

    def _range(self, unit: str) -> str:
        if self.min is None:
            return f"en fazla {self.max} {unit}"
        if self.max is None:
            return f"en az {self.min} {unit}"
        if self.min == self.max:
            return f"tam {self.min} {unit}"
        return f"{self.min}–{self.max} {unit}"

    def _judge(self, name: str, count: int, unit: str, places) -> Outcome:
        fits = (self.min is None or count >= self.min) and (self.max is None or count <= self.max)
        message = f"{name}: {count} {unit}."
        if fits:
            return _passed(message)
        return _failed(f"{name}: {count} {unit}, istenen {self._range(unit)}.", places)


class WordCount(_Limits):
    def topic(self, scope):
        return f"{_name(scope)}: kelime sayısı"

    def describe(self, scope):
        return f"{_name(scope)}: {self._range('kelime')}"

    def check(self, context, scope):
        ranges = context.paragraphs(scope)
        if ranges is None:
            return _no_section(scope)
        count = sum(word_count(context.text[slice(*r)]) for r in ranges)
        places = [_first_line(context, scope)] if scope else []
        return self._judge(_name(scope), count, "kelime", places)


def _first_line(context: RuleContext, role: str) -> tuple[int, int]:
    """Bölümün başlığı; başlık yoksa ilk paragrafı."""
    section = next(s for s in context.sections if s.role == role)
    if section.heading:
        return context.heading_range(section)
    first = section.children[0] if section.children else section
    return first.start, first.end


class ItemCount(_Limits):
    def topic(self, scope):
        return f"{_name(scope)}: adet"

    def describe(self, scope):
        unit = "kaynak" if scope == SectionRole.REFERENCES else "adet"
        return f"{_name(scope)}: {self._range(unit)}"

    def check(self, context, scope):
        if scope == SectionRole.REFERENCES:
            if not context.references:
                return _not_checked("Kaynakça kaydı bulunamadığı için denetlenemedi.")
            place = [_first_line(context, scope)]
            return self._judge(_name(scope), len(context.references), "kaynak", place)
        ranges = context.paragraphs(scope)
        if ranges is None:
            return _no_section(scope)
        items = [
            item
            for r in ranges
            for item in re.split(r"[,;•|]", context.text[slice(*r)])
            if word_count(item)
        ]
        return self._judge(_name(scope), len(items), "adet", ranges[:1])


class RequiredSections(_Params):
    # Bilinen bölüm türü veya "Özgeçmiş" gibi kurumun yazdığı başlık
    sections: list[str] = Field(min_length=1, max_length=40)

    def topic(self, scope):
        return "Zorunlu bölümler"

    def describe(self, scope):
        return f"Zorunlu bölümler: {', '.join(map(_section_name, self.sections))}"

    def check(self, context, scope):
        missing = [s for s in self.sections if find_section(context.sections, s) is None]
        if not missing:
            return _passed(f"{len(self.sections)} zorunlu bölümün hepsi var.")
        names = ", ".join(f"“{_section_name(s)}”" for s in missing)
        return _failed(f"Zorunlu bölüm bulunamadı: {names}.")


def _section_name(value: str) -> str:
    return ROLE_LABELS.get(value, value)


def find_section(sections: list[Segment], wanted: str) -> Segment | None:
    """Türü, adı veya "Tartışma ve Sonuç" gibi birleşik başlığı uyan ilk bölüm."""
    if wanted not in ROLE_LABELS:
        name = fold(wanted)
        return next((s for s in sections if fold(strip_number(s.heading or "")) == name), None)
    exact = next((s for s in sections if s.role == wanted), None)
    return exact or next(
        (s for s in sections if s.heading and mentions_role(s.heading, wanted)), None
    )


class SectionOrder(_Params):
    sections: list[str] = Field(min_length=2, max_length=40)

    def topic(self, scope):
        return "Bölüm sırası"

    def describe(self, scope):
        return f"Bölüm sırası: {' → '.join(map(_section_name, self.sections))}"

    def check(self, context, scope):
        found = [(s, find_section(context.sections, s)) for s in self.sections]
        present = [(name, section) for name, section in found if section is not None]
        if len(present) < 2:
            return _not_checked("Sırası karşılaştırılacak en az iki bölüm bulunamadı.")
        wrong = []
        latest_name, latest = present[0]
        for name, section in present[1:]:
            if section.start < latest.start:
                wrong.append((name, latest_name, section))
            else:
                latest_name, latest = name, section
        if not wrong:
            return _passed(f"Belgede bulunan {len(present)} bölüm doğru sırada.")
        details = [
            f"“{_section_name(name)}”, “{_section_name(before)}” bölümünden sonra gelmeli."
            for name, before, _ in wrong
        ]
        places = [context.heading_range(section) for _, _, section in wrong]
        return _failed(
            "Bölümlerin sırası kılavuza uymuyor." if len(details) > 1 else details[0],
            places,
            details,
        )


# Büyük harfle başlaması beklenmeyen bağlaçlar
_SMALL_WORDS = set(
    "ve veya ya da de ile ki mi mı mu mü için "
    "the a an of and or in on for to with by from as at".split()
)
_UNNUMBERED = {
    SectionRole.ABSTRACT, SectionRole.ABSTRACT_EN, SectionRole.KEYWORDS, SectionRole.KEYWORDS_EN,
    SectionRole.TOC, SectionRole.ACKNOWLEDGEMENTS, SectionRole.REFERENCES, SectionRole.APPENDIX,
    SectionRole.FRONT_MATTER,
}  # fmt: skip
_CASES = {
    "upper": "tümü büyük harf",
    "title": "her kelimenin ilk harfi büyük",
    "sentence": "yalnızca ilk harf büyük",
}


class HeadingFormat(_Params):
    level: int = Field(ge=1, le=6)
    case: Literal["upper", "title", "sentence"] | None = None
    numbered: bool = False
    no_final_punctuation: bool = False

    @model_validator(mode="after")
    def _check_any(self):
        if not (self.case or self.numbered or self.no_final_punctuation):
            raise ValueError("Başlık için en az bir koşul seçin.")
        return self

    def topic(self, scope):
        return f"{self.level}. düzey başlıkların yazımı"

    def describe(self, scope):
        parts = [
            _CASES.get(self.case or ""),
            "numaralı" if self.numbered else None,
            "sonunda noktalama yok" if self.no_final_punctuation else None,
        ]
        return f"{self.level}. düzey başlıklar: {', '.join(filter(None, parts))}"

    def check(self, context, scope):
        headings = context.headings(self.level)
        if not headings:
            return _not_checked(f"Belgede {self.level}. düzey başlık bulunamadı.")
        details, places = [], []
        for section in headings:
            problems = self._problems(section, context.format_at(section.start))
            if problems:
                details.append(f"“{section.heading}”: {', '.join(problems)}")
                places.append(context.heading_range(section))
        if not details:
            return _passed(f"{len(headings)} başlık incelendi, hepsi uygun.")
        return _failed(
            f"{len(headings)} başlığın {len(details)} tanesi {self.level}. düzey başlık "
            "düzenine uymuyor.",
            places,
            details,
        )

    def _problems(self, section: Segment, shape: ParagraphFormat | None) -> list[str]:
        problems = []
        name = strip_number(section.heading).strip()
        shown_upper = bool(shape and shape.caps)
        if self.case and not _case_fits(name, self.case, shown_upper):
            problems.append(f"{_CASES[self.case]} olmalı")
        has_number = name != section.heading.strip() or bool(shape and shape.numbered)
        if self.numbered and section.role not in _UNNUMBERED and not has_number:
            problems.append("numarası yok")
        if self.no_final_punctuation and section.heading.rstrip()[-1:] in ".:;,":
            problems.append("sonunda noktalama var")
        return problems


def _case_fits(name: str, case: str, shown_upper: bool) -> bool:
    is_upper = shown_upper or not any(c.islower() for c in name)
    if case == "upper":
        return is_upper
    words = [w for w in re.findall(r"[^\W\d_][\w'’]*", name)]
    if not words:
        return True
    # "DNA" gibi tek kısaltmadan oluşan başlık büyük harfli sayılmaz.
    if is_upper and any(len(w) > 5 for w in words):
        return False
    if case == "title":
        return all(w[0].isupper() or w.lower() in _SMALL_WORDS for w in words)
    return words[0][0].isupper()


class CitationStyleRule(_Params):
    style: Literal["apa", "ieee"]

    def topic(self, scope):
        return "Metin içi atıflar"

    def describe(self, scope):
        shape = "yazar–yıl (APA)" if self.style == "apa" else "köşeli ayraçta numara (IEEE)"
        return f"Metin içi atıflar: {shape}"

    def check(self, context, scope):
        if not context.citations:
            return _not_checked("Metinde atıf bulunamadığı için denetlenemedi.")
        wanted = AUTHOR_DATE if self.style == "apa" else NUMERIC
        wrong = [c for c in context.citations if c.format != wanted]
        if not wrong:
            return _passed(f"{len(context.citations)} atıf incelendi, hepsi istenen biçimde.")
        shape = "yazar–yıl" if self.style == "apa" else "numaralı"
        return _failed(
            f"{len(context.citations)} atfın {len(wrong)} tanesi {shape} biçiminde değil.",
            [(c.start, c.end) for c in wrong],
            [c.raw_text for c in wrong],
        )


FIELD_NAMES = {**FIELD_LABELS, "DOI": "DOI"}
_REFERENCE_TYPES = {
    "article-journal": "Dergi makalelerinde",
    "book": "Kitaplarda",
    "chapter": "Kitap bölümlerinde",
    "paper-conference": "Bildirilerde",
    "thesis": "Tezlerde",
    "webpage": "Web sayfalarında",
}


class ReferenceFields(_Params):
    fields: list[Literal[*FIELD_NAMES]] = Field(min_length=1)
    # Boşsa bütün kaynaklar
    reference_type: Literal[*_REFERENCE_TYPES] | None = None

    def topic(self, scope):
        return f"{_REFERENCE_TYPES.get(self.reference_type or '', 'Kaynakçada')} zorunlu bilgi"

    def describe(self, scope):
        where = _REFERENCE_TYPES.get(self.reference_type or "", "Kaynakçada")
        return f"{where} zorunlu bilgi: {', '.join(FIELD_NAMES[f] for f in self.fields)}"

    def check(self, context, scope):
        readable = [
            r
            for r in context.references
            if r.fields.get("title") and r.fields.get("type") != "document"
        ]
        entries = [r for r in readable if self.reference_type in (None, r.fields.get("type"))]
        if not entries:
            return _not_checked("Bu kuralın uygulanacağı kaynak bulunamadı.")
        details, places = [], []
        for entry in entries:
            present = set(entry.fields)
            if entry.fields.get("number"):
                present.add("page")
            missing = [FIELD_NAMES[f] for f in self.fields if f not in present]
            if missing:
                details.append(f"{_shorten(entry.raw_text)} (eksik: {', '.join(missing)})")
                places.append((entry.start, entry.end))
        if not details:
            return _passed(f"{len(entries)} kaynak incelendi, istenen bilgilerin hepsi var.")
        return _failed(
            f"{len(entries)} kaynağın {len(details)} tanesinde istenen bilgi bulunamadı.",
            places,
            details,
        )


def _shorten(text: str, limit: int = 80) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


class TextPattern(_Params):
    pattern: str = Field(min_length=1, max_length=300)
    mode: Literal["forbidden", "required"]
    is_regex: bool = False

    @model_validator(mode="after")
    def _check_pattern(self):
        if not self.pattern.strip():
            raise ValueError("Aranacak ifadeyi yazın.")
        try:
            compiled = self._compile()
        except regex.error as error:
            raise ValueError("Düzenli ifade geçersiz. Ayraçları kontrol edin.") from error
        if compiled.fullmatch(""):
            raise ValueError("Bu düzenli ifade boş metne de uyuyor. Daha belirli yazın.")
        return self

    def _compile(self):
        if self.is_regex:
            return regex.compile(self.pattern, regex.IGNORECASE | regex.MULTILINE)
        words = r"\s+".join(regex.escape(_plain(w)) for w in self.pattern.split())
        return regex.compile(rf"(?<!\w){words}(?!\w)")

    def topic(self, scope):
        return f"{_name(scope)}: “{self.pattern}” ifadesi"

    def describe(self, scope):
        verb = "geçmemeli" if self.mode == "forbidden" else "geçmeli"
        return f"{_name(scope)}: “{self.pattern}” {verb}"

    def check(self, context, scope):
        ranges = context.paragraphs(scope)
        if ranges is None:
            return _no_section(scope)
        text = context.text if self.is_regex else _plain(context.text)
        compiled = self._compile()
        places = []
        deadline = time.monotonic() + _PATTERN_TIMEOUT
        try:
            for start, end in ranges:
                left = max(deadline - time.monotonic(), 0.001)
                for match in compiled.finditer(text, start, end, timeout=left):
                    if match.end() > match.start():
                        places.append(match.span())
        except TimeoutError:
            return _not_checked("Desen bu belgede çok uzun sürdüğü için durduruldu. Sadeleştirin.")
        if self.mode == "required":
            if places:
                return _passed(f"“{self.pattern}” {len(places)} yerde bulundu.")
            return _failed(f"{_name(scope)}: “{self.pattern}” bulunamadı.")
        if not places:
            return _passed(f"“{self.pattern}” geçmiyor.")
        return _failed(f"{_name(scope)}: “{self.pattern}” {len(places)} yerde geçiyor.", places)


def _plain(text: str) -> str:
    """Büyük küçük harf farkını kaldırır; uzunluk ve konumlar değişmez."""
    text = text.replace("İ", "i").replace("I", "ı")
    return "".join(low if len(low := c.lower()) == 1 else c for c in text)


# --- Biçim (yalnızca Word) ------------------------------------------------------------------

_NEEDS_WORD = (
    "PDF'te yazı biçimi güvenilir ölçülemediği için denetlenemedi. Word dosyasını yükleyin."
)
_UNREADABLE = "Belgenin biçimi okunamadı. Dosyayı yeniden yükleyin."
_ALIGNMENTS = {
    "left": "sola yaslı",
    "right": "sağa yaslı",
    "center": "ortalı",
    "justify": "iki yana yaslı",
}
_TARGETS = {
    "body": "Ana metin",
    "title": "Belgenin adı",
    "heading1": "1. düzey başlıklar",
    "heading2": "2. düzey başlıklar",
    "heading3": "3. düzey başlıklar",
}
_CAPTION = re.compile(r"^\s*(?:şekil|tablo|çizelge|resim|figure|table)\s*\d", re.IGNORECASE)


class ParagraphFormatRule(_Params):
    target: Literal["body", "title", "heading1", "heading2", "heading3"]
    font: str | None = Field(default=None, max_length=80)
    size: float | None = Field(default=None, gt=0, le=100)
    line_spacing: float | None = Field(default=None, gt=0, le=5)
    alignment: Literal["left", "right", "center", "justify"] | None = None
    bold: bool | None = None

    @model_validator(mode="after")
    def _check_any(self):
        self.font = (self.font or "").strip() or None
        if all(
            value is None
            for value in (self.font, self.size, self.line_spacing, self.alignment, self.bold)
        ):
            raise ValueError("En az bir biçim özelliği girin.")
        return self

    def topic(self, scope):
        return f"{_name(scope) if scope else _TARGETS[self.target]}: yazı biçimi"

    def describe(self, scope):
        parts = [
            self.font,
            self.size and f"{_number(self.size)} punto",
            self.line_spacing and f"{_number(self.line_spacing)} satır aralığı",
            self.alignment and _ALIGNMENTS[self.alignment],
            {True: "kalın", False: "kalın değil", None: None}[self.bold],
        ]
        name = _name(scope) if scope else _TARGETS[self.target]
        return f"{name}: {', '.join(filter(None, parts))}"

    def check(self, context, scope):
        if context.measure is None:
            return _not_checked(_NEEDS_WORD)
        if context.formatting is None:
            return _not_checked(_UNREADABLE)
        ranges = self._ranges(context, scope)
        measured = [(r, shape) for r in ranges if (shape := context.format_at(r[0]))]
        if self.target == "body":
            measured = [
                (r, shape)
                for r, shape in measured
                if not shape.in_table
                and not shape.style.startswith(("caption", "resim yazısı"))
                and not _CAPTION.match(context.text[slice(*r)])
            ]
        name = _name(scope) if scope else _TARGETS[self.target]
        if not measured:
            return _not_checked(f"{name} bulunamadığı için denetlenemedi.")
        places, found = [], Counter()
        for place, shape in measured:
            problems = self._problems(shape)
            if problems:
                places.append(place)
                found.update(problems)
        if not places:
            return _passed(f"{name}: {len(measured)} paragraf incelendi, hepsi uygun.")
        return _failed(
            f"{name}: {len(measured)} paragrafın {len(places)} tanesinde biçim farklı.",
            places,
            [f"{problem}: {count} paragraf" for problem, count in found.most_common()],
        )

    def _ranges(self, context: RuleContext, scope: str | None) -> list[tuple[int, int]]:
        if self.target == "title":
            start = 0
            for line in context.text.split("\n"):
                if line[:500] == context.title:
                    return [(start, start + len(line))]
                start += len(line) + 1
            return []
        if self.target != "body":
            return [context.heading_range(s) for s in context.headings(int(self.target[-1]))]
        if scope:
            return context.paragraphs(scope) or []
        return [
            (p.start, p.end)
            for s in context.sections
            if s.role not in _UNNUMBERED
            for p in s.children
        ]

    def _problems(self, shape: ParagraphFormat) -> list[str]:
        problems = []
        if self.font and shape.font.casefold() != self.font.casefold():
            problems.append(f"yazı tipi {shape.font}")
        if self.size and abs(shape.size - self.size) > 0.01:
            problems.append(f"{_number(shape.size)} punto")
        if self.line_spacing:
            if shape.line_spacing is None:
                problems.append("satır aralığı sabit değerle verilmiş")
            elif abs(shape.line_spacing - self.line_spacing) > 0.05:
                problems.append(f"satır aralığı {_number(shape.line_spacing)}")
        if self.alignment and shape.alignment != self.alignment:
            problems.append(_ALIGNMENTS[shape.alignment])
        if self.bold is not None and shape.bold != self.bold:
            problems.append("kalın" if shape.bold else "kalın değil")
        return problems


_SIDES = {"left": "sol", "right": "sağ", "top": "üst", "bottom": "alt"}


class PageMargins(_Params):
    left: float | None = Field(default=None, ge=0, le=15)
    right: float | None = Field(default=None, ge=0, le=15)
    top: float | None = Field(default=None, ge=0, le=15)
    bottom: float | None = Field(default=None, ge=0, le=15)

    @model_validator(mode="after")
    def _check_any(self):
        if not self._wanted():
            raise ValueError("En az bir kenar boşluğu girin.")
        return self

    def _wanted(self) -> dict[str, float]:
        return {side: value for side in _SIDES if (value := getattr(self, side)) is not None}

    def topic(self, scope):
        return "Kenar boşlukları"

    def describe(self, scope):
        parts = [f"{_SIDES[side]} {_number(value)} cm" for side, value in self._wanted().items()]
        return f"Kenar boşlukları: {', '.join(parts)}"

    def check(self, context, scope):
        if context.measure is None:
            return _not_checked(_NEEDS_WORD)
        if context.formatting is None:
            return _not_checked(_UNREADABLE)
        # Kapağın kendi düzeni olabilir; yalnızca ana metnin geçtiği sayfalara bakılır.
        body = {
            shape.page_section
            for s in context.sections
            if s.role != SectionRole.FRONT_MATTER
            for p in s.children
            if (shape := context.format_at(p.start))
        }
        margins = context.formatting.margins
        details = []
        for index in sorted(i for i in body if i < len(margins)):
            for side, wanted in self._wanted().items():
                if abs(margins[index][side] - wanted) > 0.1:
                    details.append(
                        f"{_SIDES[side]} {_number(margins[index][side])} cm, "
                        f"istenen {_number(wanted)} cm"
                    )
        if not body or not margins:
            return _not_checked("Kenar boşluğu bilgisi bulunamadı.")
        details = list(dict.fromkeys(details))
        if not details:
            return _passed("Kenar boşlukları istenen değerlerde.")
        return _failed(f"Kenar boşluğu farklı: {'; '.join(details)}.", details=details)


# --- Yapay zekâ -----------------------------------------------------------------------------


class AiCheck(_Params):
    """Ölçülemeyen kural. Yanıt yoksa denetlenmemiş sayılır; kendiliğinden istek gönderilmez."""

    instruction: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def _check_instruction(self):
        self.instruction = self.instruction.strip()
        if not self.instruction:
            raise ValueError("Kuralı bir cümleyle yazın.")
        return self

    def topic(self, scope):
        return self.describe(scope)

    def describe(self, scope):
        return f"{_name(scope)}: {_shorten(self.instruction, 150)}"

    def text(self, context: RuleContext, scope: str) -> str:
        """Gönderilecek metin: yalnızca seçilen bölüm, alt başlıkları işaretli."""
        return section_text(context, context.with_subsections(scope))

    def check(self, context, scope):
        text = self.text(context, scope)
        if not text:
            return _no_section(scope)
        stored = context.ai_answers.get(fingerprint(self.instruction, text))
        if stored is None:
            outcome = _not_checked("Bu kuralı yapay zekâ değerlendirir. Henüz sorulmadı.")
            outcome.needs_ai = True
            return outcome
        answer = RuleAnswer.model_validate(stored)
        message = answer.explanation.strip()
        if answer.verdict == "meets":
            return _passed(message)
        if answer.verdict == "unclear":
            return _not_checked(message)
        return _failed(
            message, find_quotes(context.text, context.paragraphs(scope) or [], answer.quotes)
        )


def section_text(context: RuleContext, sections: list[Segment]) -> str:
    """Bir bölümün gönderilecek metni; alt başlıklar işaretlenir."""
    blocks = []
    for number, section in enumerate(sections):
        if number and section.heading:
            blocks.append(f"## {section.heading}")
        blocks += [context.text[p.start : p.end] for p in section.children]
    return "\n\n".join(blocks)


def find_quotes(
    text: str, ranges: list[tuple[int, int]], quotes: Iterable[str]
) -> list[tuple[int, int]]:
    """Alıntıların metindeki yerleri. Metinde bulunmayan alıntı atılır."""
    text = _plain(text)
    places = set()
    for quote in quotes:
        words = [regex.escape(word) for word in _plain(quote).split()]
        if not words:
            continue
        pattern = regex.compile(r"\s+".join(words))
        for start, end in ranges:
            if match := pattern.search(text, start, end):
                places.add(match.span())
                break
    return sorted(places)


_TYPES: dict[RuleType, type[_Params]] = {
    RuleType.WORD_COUNT: WordCount,
    RuleType.ITEM_COUNT: ItemCount,
    RuleType.REQUIRED_SECTIONS: RequiredSections,
    RuleType.SECTION_ORDER: SectionOrder,
    RuleType.HEADING_FORMAT: HeadingFormat,
    RuleType.CITATION_STYLE: CitationStyleRule,
    RuleType.REFERENCE_FIELDS: ReferenceFields,
    RuleType.TEXT_PATTERN: TextPattern,
    RuleType.PARAGRAPH_FORMAT: ParagraphFormatRule,
    RuleType.PAGE_MARGINS: PageMargins,
    RuleType.AI_CHECK: AiCheck,
}
_SCOPED = {
    RuleType.WORD_COUNT,
    RuleType.TEXT_PATTERN,
    RuleType.PARAGRAPH_FORMAT,
    RuleType.AI_CHECK,
}
_ITEM_SCOPES = {SectionRole.KEYWORDS, SectionRole.KEYWORDS_EN, SectionRole.REFERENCES}


def param_names(rule_type: RuleType) -> set[str]:
    return set(_TYPES[rule_type].model_fields)


def takes_scope(rule_type: RuleType) -> bool:
    return rule_type in _SCOPED or rule_type == RuleType.ITEM_COUNT


def parse_rule(rule_type: RuleType, params: dict[str, Any], scope: str | None) -> _Params:
    """Kuralı doğrular. Geçersizse kullanıcıya gösterilecek açıklamayla `ValueError` verir."""
    if rule_type == RuleType.ITEM_COUNT:
        if scope not in _ITEM_SCOPES:
            raise ValueError("Neyin sayılacağını seçin: anahtar kelimeler veya kaynakça.")
    elif rule_type == RuleType.AI_CHECK and scope in (None, SectionRole.FRONT_MATTER):
        # Kapakta ad ve numara bulunur; bütün belge de tek istekte gönderilmez.
        raise ValueError("Yapay zekânın inceleyeceği bölümü seçin.")
    elif scope is not None and rule_type not in _SCOPED:
        raise ValueError("Bu kural türü tek bir bölüme uygulanamaz.")
    try:
        parsed = _TYPES[rule_type].model_validate(params)
    except ValidationError as error:
        first = error.errors()[0]
        if first["type"] == "value_error":
            raise ValueError(str(first["ctx"]["error"])) from error
        raise ValueError("Kuralın değerleri eksik veya geçersiz.") from error
    if isinstance(parsed, ParagraphFormatRule) and scope and parsed.target != "body":
        raise ValueError("Bölüm yalnızca ana metin biçimi için seçilebilir.")
    return parsed


def required_sections(rules: Iterable[Rule], sections: list[Segment]) -> list[RequiredSection]:
    """Etkin kuralların zorunlu saydığı bölümler ve belgedeki yerleri."""
    names = dict.fromkeys(
        name
        for rule in rules
        if rule.is_active and rule.rule_type == RuleType.REQUIRED_SECTIONS
        for name in rule.params["sections"]
    )
    return [
        RequiredSection(name, section.start if (section := find_section(sections, name)) else None)
        for name in names
    ]
