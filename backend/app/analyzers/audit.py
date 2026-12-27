"""Kaynakça ve atıf denetimi. İnternet ve yapay zekâ kullanmaz; sonuç hep aynıdır."""

from dataclasses import dataclass, field
from typing import Any

from ..documents.headings import SectionRole
from ..models import Finding, FindingMethod, Segment, SegmentKind, Severity
from .citations import AUTHOR_DATE, Citation, find_citations
from .references import (
    FIELD_LABELS,
    ParsedReference,
    missing_fields,
    same_work,
    short_label,
    split_entries,
)

# Metinde aranmayan bölümler. İçindekiler ve kaynakçadaki yıllar atıf değildir.
_SKIPPED = {SectionRole.REFERENCES, SectionRole.TOC}


@dataclass
class CitationAudit:
    references: list[ParsedReference] = field(default_factory=list)
    citations: list[Citation] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    has_bibliography: bool = False


def audit_citations(text: str, segments: list[Segment]) -> CitationAudit:
    entries, body, has_bibliography = [], [], False
    for section in (s for s in segments if s.kind == SegmentKind.SECTION):
        ranges = [(p.start, p.end) for p in section.children]
        if section.role == SectionRole.REFERENCES:
            has_bibliography = True
            entries += split_entries(text, ranges)
        elif section.role not in _SKIPPED:
            body += ranges

    result = CitationAudit(references=entries, has_bibliography=has_bibliography)
    result.citations = find_citations(text, body, entries)
    # Kaynakça bulunamadıysa bütün atıflar "eksik" görünür; bu yanlış olur.
    if entries:
        _check_citations(result)
        _check_references(result)
    result.findings.sort(key=lambda finding: finding.start or 0)
    return result


def _finding(
    code: str,
    severity: Severity,
    message: str,
    where: Citation | ParsedReference,
    suggestion: str | None = None,
    **evidence: Any,
) -> Finding:
    return Finding(
        code=code,
        severity=severity,
        method=FindingMethod.DETERMINISTIC,
        message=message,
        suggestion=suggestion,
        evidence=evidence,
        start=where.start,
        end=where.end,
    )


def label_of(entry: ParsedReference) -> str:
    return short_label(entry.fields, entry.raw_text, entry.number)


def _check_citations(audit: CitationAudit) -> None:
    scope = f"Kaynakçadaki {len(audit.references)} kayıt incelendi."
    for citation in audit.citations:
        for target in citation.targets:
            if len(target.matches) > 1:
                records = [entry.raw_text for entry in target.matches]
                audit.findings.append(
                    _finding(
                        "citation_ambiguous",
                        Severity.MEDIUM,
                        f"{target.label} atfı kaynakçada {len(records)} kayda uyuyor.",
                        citation,
                        "Aynı yazarın aynı yıldaki yayınlarını 2020a, 2020b biçiminde ayırın."
                        if citation.format == AUTHOR_DATE
                        else "Kaynakçadaki numaraları düzeltin.",
                        records=records,
                    )
                )
            elif target.matches:
                continue
            elif target.other_years:
                audit.findings.append(
                    _finding(
                        "citation_year_mismatch",
                        Severity.HIGH,
                        f"{target.label} atfındaki yıl kaynakçadakiyle uyuşmuyor.",
                        citation,
                        "Yılı atıfta veya kaynakçada düzeltin. Farklı yayınsa kaynakçaya ekleyin.",
                        records=[entry.raw_text for entry in target.other_years],
                    )
                )
            else:
                audit.findings.append(
                    _finding(
                        "citation_not_in_bibliography",
                        Severity.HIGH if target.certain else Severity.MEDIUM,
                        f"{target.label} kaynakçada bulunamadı."
                        if target.certain
                        else f"{target.label} bir atıfsa kaynakçada karşılığı bulunamadı.",
                        citation,
                        "Kaynağı kaynakçaya ekleyin veya atfı düzeltin.",
                        scope=scope,
                    )
                )


def _check_references(audit: CitationAudit) -> None:
    cited = {id(entry) for c in audit.citations for t in c.targets for entry in t.matches}
    # Yıl uyuşmazlığı zaten bildirildi; aynı kaynak ayrıca "atıf yok" sayılmaz.
    cited |= {id(entry) for c in audit.citations for t in c.targets for entry in t.other_years}
    scope = f"Metinde bulunan {len(audit.citations)} atıf incelendi."
    for index, entry in enumerate(audit.references):
        label = label_of(entry)
        if id(entry) not in cited:
            audit.findings.append(
                _finding(
                    "reference_not_cited",
                    Severity.MEDIUM,
                    f"{label} kaynakçada var ama metinde bu kaynağa atıf bulunamadı.",
                    entry,
                    "Metinde atıf yapın veya kaydı kaynakçadan çıkarın.",
                    scope=scope,
                )
            )
        twin = next(
            (e for e in audit.references[:index] if same_work(e.fields, entry.fields)), None
        )
        if twin:
            audit.findings.append(
                _finding(
                    "reference_duplicate",
                    Severity.MEDIUM,
                    f"{label} kaynakçada iki kez yer alıyor.",
                    entry,
                    "Kayıtlardan birini silin.",
                    records=[twin.raw_text],
                )
            )
        if not entry.fields.get("title") or entry.fields["type"] == "document":
            audit.findings.append(
                _finding(
                    "reference_not_parsed",
                    Severity.INFO,
                    f"{label} kaydının alanları ayırt edilemedi. Eksik bilgi denetimi yapılamadı.",
                    entry,
                    "Kaydın yazım düzenini kontrol edin.",
                )
            )
        elif missing := missing_fields(entry.fields):
            names = [FIELD_LABELS[name] for name in missing]
            audit.findings.append(
                _finding(
                    "reference_incomplete",
                    Severity.MEDIUM,
                    f"{label} kaydında {_join(names)} bulunamadı.",
                    entry,
                    "Eksik bilgiyi özgün yayından ekleyin.",
                    missing=missing,
                )
            )


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} ve {names[-1]}"
