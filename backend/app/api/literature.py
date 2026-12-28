"""Literatür tarama. Yayınlar OpenAlex'ten gelir, yapay zekâya yalnızca onaylanan metin gider."""

from concurrent.futures import ThreadPoolExecutor
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Request
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.orm import Session

from ..ai import AiUnavailable
from ..ai.rule_check import fingerprint
from ..literature.prompts import (
    COMPARE_QUESTION,
    COMPARE_SYSTEM,
    QUERY_QUESTION,
    QUERY_SYSTEM,
    VERSION,
    CompareAnswer,
    QueryAnswer,
    check_rows,
    compare_text,
    topic_message,
)
from ..literature.publications import (
    ENGLISH,
    TOPIC,
    TURKISH,
    Publication,
    clean_query,
    from_work,
    merge,
)
from ..models import LiteratureAnswer
from ..sources import SourceUnavailable
from .ai import AiApproval, AiPreview, check_approval, make_preview
from .documents import DbSession

router = APIRouter(prefix="/literature", tags=["literatür tarama"])

Topic = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
WorkId = Annotated[str, StringConstraints(pattern=r"^W\d{1,15}$")]

_NO_ACCESS = "OpenAlex'e ulaşılamadı. İnternet bağlantınızı kontrol edip yeniden deneyin."
_SHOWN_REFERENCES = 5


class TopicInput(BaseModel):
    topic: Topic = Field(min_length=3)


class TopicApproval(TopicInput, AiApproval):
    pass


class Queries(BaseModel):
    turkish: str
    english: str


class SearchInput(BaseModel):
    topic: Topic = ""
    turkish: Topic = ""
    english: Topic = ""
    # Bu yıl ve sonrası
    since: int | None = Field(default=None, ge=1900, le=2100)


class PublicationView(BaseModel):
    id: str
    title: str
    authors: list[str]
    year: int | None
    venue: str | None
    type: str
    language: str | None
    citations: int
    doi: str | None
    url: str
    pdf_url: str | None
    open_access: bool
    reference_count: int
    # Özetin kendisi gösterilmez, hakkı yayıncıda veya yazardadır (docs/04-veri-ve-yz.md).
    has_abstract: bool
    retracted: bool
    # Sıralamanın gerekçesi
    found_by: list[str]
    title_words: list[str]


class SearchResult(BaseModel):
    publications: list[PublicationView]
    # Birleştirilen tekrar sayısı
    merged: int
    # Yanıt vermeyen aramalar
    failed: list[str]


class ReferenceView(BaseModel):
    title: str
    authors: list[str]
    year: int | None
    url: str


class ReferencesView(BaseModel):
    total: int
    # En çok atıf alanlar
    publications: list[ReferenceView]


class Selection(BaseModel):
    ids: list[WorkId] = Field(min_length=2, max_length=6)


class SelectionApproval(Selection, AiApproval):
    pass


class CellView(BaseModel):
    text: str
    quote: str
    supported: bool


class CompareRowView(BaseModel):
    id: str
    title: str
    authors: list[str]
    year: int | None
    url: str
    # Yanıtta bu yayın yoksa boştur.
    cells: dict[str, CellView] | None


@router.post("/queries/preview")
def preview_queries(data: TopicInput, request: Request) -> AiPreview:
    """Hiçbir şey göndermez. Konu adres satırına yazılmasın diye POST kullanılır."""
    return make_preview(
        request, "Araştırma konunuz", QUERY_QUESTION, data.topic, _query_mark(data.topic)
    )


@router.post("/queries")
def suggest_queries(data: TopicApproval, request: Request, session: DbSession) -> Queries:
    """Onaylanan konu cümlesini gönderir; kullanıcının düzenleyeceği sözcükleri döndürür."""
    mark = _query_mark(data.topic)
    check_approval(data, mark)
    answer = _ask(session, request, mark, QUERY_SYSTEM, topic_message(data.topic), QueryAnswer)
    return Queries(**QueryAnswer(**answer).cleaned())


@router.post("/search")
def search(data: SearchInput, request: Request) -> SearchResult:
    """Üç aramayı aynı anda yapar. Biri yanıt vermezse ötekilerin sonucu gösterilir."""
    # Cümleyle arama yoğun saatte sık reddedilir; ek sonuç olduğu için beklenmez.
    searches = [
        (TURKISH, "search", clean_query(data.turkish), 3),
        (ENGLISH, "search", clean_query(data.english), 3),
        (TOPIC, "search.semantic", clean_query(data.topic), 1),
    ]
    if not any(query for _, field, query, _ in searches if field == "search"):
        raise HTTPException(422, "En az bir dilde arama sözcüğü yazın.")

    def run(task: tuple[str, str, str, int]) -> list[Publication] | None:
        _, field, query, attempts = task
        # İstemci iş parçacıkları arasında paylaşılamaz.
        with request.app.state.make_source_client() as client:
            try:
                works = client.literature(
                    field, query, data.since if field == "search" else None, attempts=attempts
                )
            except SourceUnavailable:
                return None
        found = [item for work in works if (item := from_work(work))]
        return [p for p in found if not data.since or (p.year or 0) >= data.since]

    wanted = [task for task in searches if task[2]]
    with ThreadPoolExecutor(len(wanted)) as pool:
        answers = dict(zip([task[0] for task in wanted], pool.map(run, wanted), strict=True))
    results = {name: found for name, found in answers.items() if found is not None}
    if not results:
        raise HTTPException(502, _NO_ACCESS)
    total = sum(len(found) for found in results.values())
    merged = merge(results, [task[2] for task in wanted if task[1] == "search"])
    return SearchResult(
        publications=[_view(item) for item in merged],
        merged=total - len(merged),
        failed=[name for name in answers if name not in results],
    )


@router.get("/works/{work_id}/references")
def read_references(
    work_id: Annotated[str, Path(pattern=r"^W\d{1,15}$")], request: Request
) -> ReferencesView:
    """Yayının kaynakçasından en çok atıf alan birkaç kayıt"""
    with request.app.state.make_source_client() as client:
        try:
            found = client.works([work_id])
            ids = [url.rsplit("/", 1)[-1] for work in found for url in work["referenced_works"]]
            # OpenAlex tek sorguda en çok 100 numara kabul eder.
            works = client.works(ids[:100], _SHOWN_REFERENCES) if ids else []
        except SourceUnavailable as error:
            raise HTTPException(502, _NO_ACCESS) from error
    items = [item for work in works if (item := from_work(work))]
    return ReferencesView(
        total=len(ids),
        publications=[
            ReferenceView(title=p.title, authors=p.authors, year=p.year, url=p.url) for p in items
        ],
    )


@router.post("/comparison/preview")
def preview_comparison(data: Selection, request: Request) -> AiPreview:
    """Özetleri OpenAlex'ten alır, yapay zekâya bir şey göndermez."""
    publications = _selected(request, data.ids)
    text = compare_text(publications)
    section = f"{len(publications)} yayının başlığı ve özeti"
    return make_preview(request, section, COMPARE_QUESTION, text, _compare_mark(text))


@router.post("/comparison")
def compare(data: SelectionApproval, request: Request, session: DbSession) -> list[CompareRowView]:
    """Onaylanan özetleri gönderir. Her hücrenin dayanağı yayının özetinde aranır."""
    publications = _selected(request, data.ids)
    text = compare_text(publications)
    mark = _compare_mark(text)
    check_approval(data, mark)
    answer = _ask(session, request, mark, COMPARE_SYSTEM, text, CompareAnswer)
    return [
        CompareRowView(
            id=item.id,
            title=item.title,
            authors=item.authors,
            year=item.year,
            url=item.url,
            cells=cells and {name: CellView(**vars(cell)) for name, cell in cells.items()},
        )
        for item, cells in zip(publications, check_rows(answer, publications), strict=True)
    ]


def _query_mark(topic: str) -> str:
    return fingerprint(QUERY_QUESTION, topic, VERSION)


def _compare_mark(text: str) -> str:
    return fingerprint(COMPARE_QUESTION, text, VERSION)


def _view(item: Publication) -> PublicationView:
    values = {
        name: value for name, value in vars(item).items() if name not in ("abstract", "ranks")
    }
    return PublicationView(**values, has_abstract=bool(item.abstract), found_by=list(item.ranks))


def _selected(request: Request, ids: list[str]) -> list[Publication]:
    """Seçilen yayınlar, seçim sırasıyla. Özet tarayıcıdan değil, kaynağından alınır."""
    if len(set(ids)) != len(ids):
        raise HTTPException(422, "Aynı yayın iki kez seçilmiş.")
    with request.app.state.make_source_client() as client:
        try:
            found = {p.id: p for work in client.works(ids) if (p := from_work(work))}
        except SourceUnavailable as error:
            raise HTTPException(502, _NO_ACCESS) from error
    if any(not found[i].abstract if i in found else True for i in ids):
        raise HTTPException(422, "Seçilen yayınlardan birinin özeti yok. Seçimi değiştirin.")
    return [found[i] for i in ids]


def _ask(
    session: Session,
    request: Request,
    mark: str,
    system: str,
    message: str,
    answer_type: type[BaseModel],
) -> dict:
    """Aynı metin için kayıtlı yanıt varsa istek göndermez."""
    if stored := session.get(LiteratureAnswer, mark):
        return stored.answer
    client = request.app.state.make_ai_client()
    # Yanıt beklenirken veritabanı kilitli kalmasın.
    session.commit()
    try:
        answer = client.ask(system, message, answer_type).model_dump()
    except AiUnavailable as error:
        raise HTTPException(502, str(error)) from error
    session.merge(LiteratureAnswer(fingerprint=mark, model=client.model, answer=answer))
    session.commit()
    return answer
