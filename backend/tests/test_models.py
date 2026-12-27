import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.models import (
    AnalysisModule,
    AnalysisRun,
    Base,
    Document,
    Finding,
    FindingMethod,
    InstitutionProfile,
    InTextCitation,
    Reference,
    Rule,
    Segment,
    SegmentKind,
    Severity,
    VerificationStatus,
)


def make_document() -> Document:
    body = "Giriş\nÖğrenme artmıştır [1]."
    start = body.index("[1]")
    reference = Reference(position=1, raw_text="[1] Yılmaz, I. (2020).")
    citation = InTextCitation(
        raw_text="[1]",
        citation_format="numeric",
        start=start,
        end=start + 3,
        references=[reference],
    )
    return Document(
        title="Deneme",
        filename="d.docx",
        media_type="x",
        text=body,
        segments=[Segment(kind=SegmentKind.SECTION, heading="Giriş", start=0, end=len(body))],
        references=[reference],
        citations=[citation],
        runs=[
            AnalysisRun(
                module=AnalysisModule.CITATIONS,
                findings=[
                    Finding(
                        code="x",
                        severity=Severity.LOW,
                        method=FindingMethod.DETERMINISTIC,
                        message="Örnek",
                        start=start,
                        end=start + 3,
                    )
                ],
            )
        ],
    )


def test_positions_and_links_survive_round_trip(session):
    session.add(make_document())
    session.commit()
    session.expire_all()
    document = session.scalars(select(Document)).one()
    citation = document.citations[0]
    assert document.text[citation.start : citation.end] == citation.raw_text
    assert citation.references == document.references


def test_deleting_document_removes_everything_linked_to_it(session):
    document = make_document()
    session.add(document)
    session.commit()
    session.delete(document)
    session.commit()
    remaining = {
        table.name: session.scalar(select(func.count()).select_from(table))
        for table in Base.metadata.sorted_tables
    }
    assert set(remaining.values()) == {0}, remaining


def test_database_itself_cascades_deletes(session):
    session.add(make_document())
    session.commit()
    session.execute(text("DELETE FROM documents"))
    session.commit()
    assert session.scalar(select(func.count()).select_from(Finding)) == 0


def test_safe_defaults(session):
    document = make_document()
    rule = Rule(name="Özet uzunluğu", rule_type="word_count", params={"min": 150, "max": 250})
    session.add_all([document, InstitutionProfile(name="Enstitü", rules=[rule])])
    session.commit()
    assert document.external_ai_consent is False
    assert document.references[0].verification_status is VerificationStatus.UNCHECKED
    assert rule.is_active is False


def test_reversed_range_is_rejected(session):
    document = make_document()
    document.segments[0].start, document.segments[0].end = 5, 2
    session.add(document)
    with pytest.raises(IntegrityError):
        session.commit()
