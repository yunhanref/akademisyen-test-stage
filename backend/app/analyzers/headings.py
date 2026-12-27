"""Bölüm başlıklarındaki yazım, numara ve düzey hataları. Kurum kuralı gerektirmez."""

import re
from collections.abc import Iterator

from ..documents.headings import SectionRole, find_role, heading_number, suggest_name
from ..models import Finding, FindingMethod, Segment, SegmentKind, Severity

# Daha büyük atlama başlık numarası değildir: "12 Eylül Dönemi"
_MAX_GAP = 5
_CHAPTER = re.compile(r"^\s*(?:bölüm|chapter|section)\s", re.IGNORECASE)
_EDIT_HINT = "Başlık metinde varsa uygulamaya gösterin."


def audit_headings(segments: list[Segment], *, check_levels: bool) -> list[Finding]:
    """`check_levels` yalnızca Word'de doğru olmalı. PDF'te düzey bilgisi yoktur, tahmindir."""
    sections = [s for s in segments if s.kind == SegmentKind.SECTION and s.heading]
    findings = [*_spelling(sections), *_numbers(sections)]
    if check_levels:
        findings += _levels(sections)
    return sorted(findings, key=lambda finding: finding.start)


def _finding(
    code: str, severity: Severity, section: Segment, message: str, suggestion: str, scope: str
) -> Finding:
    return Finding(
        code=code,
        severity=severity,
        method=FindingMethod.DETERMINISTIC,
        message=message,
        suggestion=suggestion,
        evidence={"scope": scope},
        start=section.start,
        end=section.start + len(section.heading),
    )


def _spelling(sections: list[Segment]) -> Iterator[Finding]:
    for section in sections:
        name = suggest_name(section.heading)
        if name is None:
            continue
        # Belgede "Giriş" zaten varsa "Kiriş" büyük olasılıkla ayrı bir konudur.
        if find_role(section.heading) is None and any(
            other is not section and find_role(other.heading) == find_role(name)
            for other in sections
        ):
            continue
        yield _finding(
            "heading_misspelled",
            Severity.MEDIUM,
            section,
            f"“{section.heading}” başlığı “{name}” yerine yazılmış olabilir.",
            f"Kastettiğiniz “{name}” ise belgede düzeltin.",
            "Başlık, bilinen bölüm adlarıyla karşılaştırıldı.",
        )


def _numbers(sections: list[Segment]) -> Iterator[Finding]:
    numbered: list[tuple[Segment, tuple[int, ...]]] = []
    for section in sections:
        # Eklerdeki numaralar ana metnin sırasını sürdürmez.
        if section.role in (SectionRole.REFERENCES, SectionRole.APPENDIX):
            break
        if number := heading_number(section.heading):
            numbered.append((section, number))
    scope = f"Numarası yazılı {len(numbered)} başlık incelendi."

    def finding(section: Segment, message: str, suggestion: str) -> Finding:
        return _finding("heading_number", Severity.MEDIUM, section, message, suggestion, scope)

    # Aynı üst numaranın altında en son görülen: () -> 2, (2,) -> 3
    last: dict[tuple[int, ...], int] = {}
    seen: dict[tuple[int, ...], Segment] = {}
    everywhere = {number for _, number in numbered}
    has_chapters = any(_CHAPTER.match(section.heading) for section, _ in numbered)
    for section, number in numbered:
        parent, current = number[:-1], number[-1]
        # "BÖLÜM 2" altında "1. ..." diye yeniden başlayan numaralar ana sıraya girmez.
        if has_chapters and not parent and not _CHAPTER.match(section.heading):
            continue
        if number in seen:
            yield finding(
                section,
                f"“{section.heading}” ile “{seen[number].heading}” aynı numarayı taşıyor.",
                "Numaralardan birini düzeltin.",
            )
            continue
        previous = last.get(parent)
        # Numarasız "Giriş"ten sonra 2 ile başlamak olağandır; 2.2 ile başlamak değildir.
        expected = previous + 1 if previous is not None else (1 if parent else current)
        if current - expected > _MAX_GAP:
            continue
        seen[number] = section
        last[parent] = max(current, previous or 0)
        if parent and previous is None and parent not in seen and () in last:
            seen[parent] = section
            yield finding(
                section,
                f"“{section.heading}” başlığından önce {_join(parent)} numaralı başlık yok.",
                f"Numarayı düzeltin. {_EDIT_HINT}",
            )
        elif current > expected:
            missing = [(*parent, value) for value in range(expected, current)]
            if any(value in everywhere for value in missing):
                yield finding(
                    section,
                    f"“{section.heading}” başlığının numarası sırayı bozuyor.",
                    "Başlıkların sırasını veya numaralarını düzeltin.",
                )
            else:
                names = _join(missing[0])
                if len(missing) > 1:
                    names += f"–{_join(missing[-1])}"
                yield finding(
                    section,
                    f"“{section.heading}” başlığından önce {names} numaralı başlık yok.",
                    f"Numarayı düzeltin. {_EDIT_HINT}",
                )


def _join(number: tuple[int, ...]) -> str:
    return ".".join(map(str, number))


def _levels(sections: list[Segment]) -> Iterator[Finding]:
    previous = None
    for section in sections:
        level = section.level or 1
        # Numaralı başlıkta aynı hata numaradan bulunur; iki kez bildirilmez.
        if previous and level > previous + 1 and not heading_number(section.heading):
            yield _finding(
                "heading_level",
                Severity.LOW,
                section,
                f"“{section.heading}” {level}. düzey başlık, ama üstünde "
                f"{previous + 1}. düzey başlık yok.",
                f"Word'de bu başlığın stilini “Başlık {previous + 1}” yapın.",
                "Word dosyasındaki başlık düzeyleri karşılaştırıldı.",
            )
        previous = level
