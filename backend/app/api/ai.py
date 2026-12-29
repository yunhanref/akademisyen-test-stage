"""Yapay zekâ istekleri. Önce gönderilecek metin gösterilir, onaydan sonra gönderilir."""

from dataclasses import dataclass

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ai import PROVIDER, AiUnavailable
from ..ai.rule_check import SYSTEM, RuleAnswer, fingerprint, user_message
from ..ai.tasks import TASKS, VERSION, TaskAnswer, TaskItem, task_message
from ..analyzers.rules import (
    AiCheck,
    RuleContext,
    RuleType,
    find_quotes,
    find_section,
    parse_rule,
    section_text,
)
from ..analyzers.service import refresh_rules, rule_context
from ..documents.headings import ROLE_LABELS, SectionRole, strip_number
from ..documents.structure import word_count
from ..models import AiAnswer, InstitutionProfile, Rule, Segment
from .documents import DbSession, DocumentDetail, document_detail, get_document

router = APIRouter(tags=["yapay zekâ"])

MAX_CHARACTERS = 60_000

_ABSTRACTS = (SectionRole.ABSTRACT, SectionRole.ABSTRACT_EN)
# Dil incelemesi istenmeyen bölümler; teşekkür ve kapakta kişi adları bulunur.
_NOT_PROSE = {
    SectionRole.FRONT_MATTER,
    SectionRole.KEYWORDS,
    SectionRole.KEYWORDS_EN,
    SectionRole.TOC,
    SectionRole.ACKNOWLEDGEMENTS,
    SectionRole.REFERENCES,
    SectionRole.APPENDIX,
}


class AiPreview(BaseModel):
    """Onay penceresinde gösterilenler: ne, nereye gidecek."""

    provider: str
    model: str
    configured: bool
    # Gidecek bölümlerin adı
    section: str
    # Kural veya hazır soru
    instruction: str
    text: str
    word_count: int
    # Onayla birlikte geri gönderilir; metin değiştiyse istek yapılmaz.
    fingerprint: str


class AiApproval(BaseModel):
    fingerprint: str


@router.get("/documents/{document_id}/ai-rules/{rule_id}")
def preview_ai_rule(
    document_id: int, rule_id: int, request: Request, session: DbSession
) -> AiPreview:
    """Hiçbir şey göndermez."""
    rule, parsed, text = _load(session, document_id, rule_id)
    key = fingerprint(parsed.instruction, text)
    return make_preview(request, ROLE_LABELS[rule.scope], parsed.instruction, text, key)


@router.post("/documents/{document_id}/ai-rules/{rule_id}")
def send_ai_rule(
    document_id: int, rule_id: int, approval: AiApproval, request: Request, session: DbSession
) -> DocumentDetail:
    """Kullanıcının pencerede gördüğü metni gönderir ve sonucu saklar."""
    _, parsed, text = _load(session, document_id, rule_id)
    key = fingerprint(parsed.instruction, text)
    check_approval(approval, key)
    message = user_message(parsed.instruction, text)
    _ask(session, document_id, key, request, SYSTEM, message, RuleAnswer)
    document = get_document(session, document_id)
    refresh_rules(session, document)
    session.commit()
    return document_detail(session, document)


# --- Hazır sorular --------------------------------------------------------------------------


class TaskPlace(BaseModel):
    start: int
    end: int


class TaskItemView(BaseModel):
    title: str
    status: str
    note: str
    # Alıntı metinde bulunamadıysa boştur.
    place: TaskPlace | None


class TaskOption(BaseModel):
    """Sorunun sorulabileceği metin. `items` boş değilse yanıtı alınmıştır."""

    section: int
    label: str
    word_count: int
    items: list[TaskItemView] | None


class TaskView(BaseModel):
    key: str
    question: str
    options: list[TaskOption]


@dataclass
class _Source:
    section: int
    label: str
    text: str
    ranges: list[tuple[int, int]]


@router.get("/documents/{document_id}/ai-tasks")
def read_tasks(document_id: int, session: DbSession) -> list[TaskView]:
    """Hazır sorular ve alınmış yanıtlar. Hiçbir şey göndermez."""
    context = rule_context(session, get_document(session, document_id))
    return [_task_view(context, key) for key in TASKS]


@router.get("/documents/{document_id}/ai-tasks/{key}")
def preview_task(
    document_id: int, key: str, section: int, request: Request, session: DbSession
) -> AiPreview:
    """Hiçbir şey göndermez."""
    context = rule_context(session, get_document(session, document_id))
    source = _source(context, key, section)
    mark = _task_fingerprint(key, source.text)
    return make_preview(request, source.label, TASKS[key].question, source.text, mark)


@router.post("/documents/{document_id}/ai-tasks/{key}")
def send_task(
    document_id: int,
    key: str,
    section: int,
    approval: AiApproval,
    request: Request,
    session: DbSession,
) -> TaskView:
    """Kullanıcının pencerede gördüğü metni gönderir ve sonucu saklar."""
    source = _source(rule_context(session, get_document(session, document_id)), key, section)
    mark = _task_fingerprint(key, source.text)
    check_approval(approval, mark)
    message = task_message(source.text)
    _ask(session, document_id, mark, request, TASKS[key].system, message, TaskAnswer)
    session.commit()
    return _task_view(rule_context(session, get_document(session, document_id)), key)


def _task_fingerprint(key: str, text: str) -> str:
    return fingerprint(key, text, f"soru-{VERSION}")


def _sources(context: RuleContext, key: str) -> list[_Source]:
    """Sorunun sorulabileceği bölümler. Kapak ve belgenin adı hiçbir zaman gönderilmez."""
    if key == "abstract":
        found = [s for role in _ABSTRACTS if (s := find_section(context.sections, role))]
        return [source for s in found if (source := _read(context, [s]))]
    if key == "consistency":
        first = find_section(context.sections, SectionRole.INTRODUCTION)
        last = find_section(context.sections, SectionRole.CONCLUSION)
        both = _read(context, [first, last]) if first and last and first is not last else None
        return [both] if both else []
    return [
        source
        for s in context.sections
        if s.heading
        and s.role not in _NOT_PROSE
        and s.heading.strip() != context.title.strip()
        and (source := _read(context, [s]))
    ]


def _read(context: RuleContext, sections: list[Segment]) -> _Source | None:
    trees = [context.subtree(context.sections.index(s)) for s in sections]
    texts = [section_text(context, tree) for tree in trees]
    if not all(texts):
        return None
    names = [strip_number(s.heading or "") or ROLE_LABELS.get(s.role or "", "") for s in sections]
    if len(sections) > 1:
        texts = [f"# {name}\n\n{text}" for name, text in zip(names, texts, strict=True)]
    return _Source(
        section=sections[0].start,
        label=" ve ".join(names),
        text="\n\n".join(texts),
        ranges=[(p.start, p.end) for tree in trees for s in tree for p in s.children],
    )


def _source(context: RuleContext, key: str, section: int) -> _Source:
    if key not in TASKS:
        raise HTTPException(404, "Soru bulunamadı.")
    source = next((s for s in _sources(context, key) if s.section == section), None)
    if source is None:
        raise HTTPException(422, "Bölüm belgede bulunamadı. Sayfayı yenileyin.")
    _check_length(source.text)
    return source


def _task_view(context: RuleContext, key: str) -> TaskView:
    options = []
    for source in _sources(context, key):
        stored = context.ai_answers.get(_task_fingerprint(key, source.text))
        items = None
        if stored is not None:
            items = [_item_view(context, source, i) for i in TaskAnswer(**stored).items]
        options.append(
            TaskOption(
                section=source.section,
                label=source.label,
                word_count=word_count(source.text),
                items=items,
            )
        )
    return TaskView(key=key, question=TASKS[key].question, options=options)


def _item_view(context: RuleContext, source: _Source, item: TaskItem) -> TaskItemView:
    places = find_quotes(context.text, source.ranges, [item.quote])
    place = TaskPlace(start=places[0][0], end=places[0][1]) if places else None
    return TaskItemView(title=item.title, status=item.status, note=item.note, place=place)


# --- Genel denetim --------------------------------------------------------------------------


class GeneralItem(BaseModel):
    """Tek istek. Dolu olan alana göre hazır soru veya kurum kuralı olarak gönderilir."""

    task: str | None = None
    section: int | None = None
    rule_id: int | None = None
    question: str
    label: str
    text: str
    word_count: int
    fingerprint: str


class GeneralPreview(BaseModel):
    configured: bool
    items: list[GeneralItem]


@router.get("/documents/{document_id}/ai-general")
def preview_general(document_id: int, request: Request, session: DbSession) -> GeneralPreview:
    """Henüz yanıtı olmayan bütün sorular. Hiçbir şey göndermez; her soru kendi adresine gider."""
    document = get_document(session, document_id)
    context = rule_context(session, document)
    items = []
    for key, task in TASKS.items():
        for source in _general_sources(context, key)[0]:
            mark = _task_fingerprint(key, source.text)
            if mark not in context.ai_answers:
                items.append(
                    GeneralItem(
                        task=key,
                        section=source.section,
                        question=task.question,
                        label=source.label,
                        text=source.text,
                        word_count=word_count(source.text),
                        fingerprint=mark,
                    )
                )
    profile = document.profile_id and session.get(InstitutionProfile, document.profile_id)
    for rule in sorted(profile.rules, key=lambda rule: rule.id) if profile else []:
        parsed = parse_rule(RuleType(rule.rule_type), rule.params, rule.scope)
        if not rule.is_active or not isinstance(parsed, AiCheck):
            continue
        text = parsed.text(context, rule.scope)
        mark = fingerprint(parsed.instruction, text)
        if text and len(text) <= MAX_CHARACTERS and mark not in context.ai_answers:
            items.append(
                GeneralItem(
                    rule_id=rule.id,
                    question=parsed.instruction,
                    label=ROLE_LABELS[rule.scope],
                    text=text,
                    word_count=word_count(text),
                    fingerprint=mark,
                )
            )
    client = request.app.state.make_ai_client()
    return GeneralPreview(configured=client.configured, items=items)


def _general_sources(context: RuleContext, key: str) -> tuple[list[_Source], list[_Source]]:
    """Genel denetimde sorulacak metinler ve tek isteğe sığmadığı için sorulamayanlar."""
    wanted: list[_Source] = []
    too_long: list[_Source] = []
    covered: set[tuple[int, int]] = set()
    for source in _sources(context, key):
        # Alt bölümler üst bölümle birlikte gider; aynı metin iki kez gönderilmez.
        if covered.issuperset(source.ranges):
            continue
        if len(source.text) > MAX_CHARACTERS:
            too_long.append(source)
        else:
            covered.update(source.ranges)
            wanted.append(source)
    # Uzun bölümün bütün alt bölümleri ayrı ayrı sorulabiliyorsa eksik kalan metin yoktur.
    return wanted, [source for source in too_long if not covered.issuperset(source.ranges)]


@dataclass
class TaskSummary:
    """Hazır soruların durumu ve alınmış yanıtlar"""

    total: int
    done: int
    too_long: list[str]
    # Soru, bölümün adı ve yanıttaki öğe
    items: list[tuple[str, str, TaskItemView]]


def task_summary(context: RuleContext) -> TaskSummary:
    summary = TaskSummary(0, 0, [], [])
    for key in TASKS:
        wanted, too_long = _general_sources(context, key)
        marks = [_task_fingerprint(key, source.text) for source in wanted]
        summary.total += len(marks)
        summary.done += sum(mark in context.ai_answers for mark in marks)
        summary.too_long += [source.label for source in too_long]
        for option in _task_view(context, key).options:
            summary.items += [(key, option.label, item) for item in option.items or []]
    return summary


# --- Ortak ----------------------------------------------------------------------------------


def make_preview(request: Request, section: str, question: str, text: str, key: str) -> AiPreview:
    client = request.app.state.make_ai_client()
    return AiPreview(
        provider=PROVIDER,
        model=client.model,
        configured=client.configured,
        section=section,
        instruction=question,
        text=text,
        word_count=word_count(text),
        fingerprint=key,
    )


def check_approval(approval: AiApproval, key: str) -> None:
    if approval.fingerprint != key:
        raise HTTPException(409, "Metin veya kural bu sırada değişti. Pencereyi yeniden açın.")


def _check_length(text: str) -> None:
    if len(text) > MAX_CHARACTERS:
        raise HTTPException(422, "Bölüm tek istekte gönderilemeyecek kadar uzun.")


def _ask(
    session: Session,
    document_id: int,
    key: str,
    request: Request,
    system: str,
    message: str,
    answer_type: type[BaseModel],
) -> None:
    """Yanıtı saklar. Aynı metin ve soru için kayıtlı yanıt varsa istek göndermez."""
    if _is_stored(session, document_id, key):
        return
    client = request.app.state.make_ai_client()
    # Yanıt beklenirken veritabanı kilitli kalmasın.
    session.commit()
    try:
        answer = client.ask(system, message, answer_type)
    except AiUnavailable as error:
        raise HTTPException(502, str(error)) from error
    session.expire_all()
    # Belge bu sırada silinmiş veya aynı soru ikinci kez sorulmuş olabilir.
    get_document(session, document_id)
    if not _is_stored(session, document_id, key):
        session.add(
            AiAnswer(
                document_id=document_id,
                fingerprint=key,
                model=client.model,
                answer=answer.model_dump(),
            )
        )
        session.flush()


def _is_stored(session: Session, document_id: int, key: str) -> bool:
    query = select(AiAnswer.id).where(
        AiAnswer.document_id == document_id, AiAnswer.fingerprint == key
    )
    return session.scalar(query) is not None


def _load(session: Session, document_id: int, rule_id: int) -> tuple[Rule, AiCheck, str]:
    document = get_document(session, document_id)
    rule = session.get(Rule, rule_id)
    if rule is None:
        raise HTTPException(404, "Kural bulunamadı.")
    parsed = parse_rule(RuleType(rule.rule_type), rule.params, rule.scope)
    if not isinstance(parsed, AiCheck):
        raise HTTPException(422, "Bu kural yapay zekâ gerektirmiyor.")
    text = parsed.text(rule_context(session, document), rule.scope)
    if not text:
        raise HTTPException(422, "Kuralın uygulanacağı bölüm belgede bulunamadı.")
    _check_length(text)
    return rule, parsed, text
