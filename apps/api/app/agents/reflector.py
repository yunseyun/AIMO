"""Grounded weekly reflection: the LLM chooses emphasis, never invents facts or writes state."""
from dataclasses import asdict, dataclass
from datetime import date, timedelta
import json
import re
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.agents.learner import duration_for


@dataclass(frozen=True)
class ReviewIntent:
    action: Literal['generate', 'followup', 'clarify']
    week: date | None = None
    section: Literal['results', 'blockers', 'next', 'basis'] | None = None


def parse_review_turn(message: str, today: date) -> ReviewIntent | None:
    text = ' '.join(message.strip().rstrip('.!。！?？ ').split())
    if any(c in message for c in '\n\r;；"“”'):
        return None
    monday = today - timedelta(days=today.weekday())
    followups = {'회고 결과 더 알려줘': 'results', '회고에서 막혔던 점 알려줘': 'blockers',
                 '회고 기준 다음 주 뭐부터 할까': 'next', '회고 근거 알려줘': 'basis'}
    if text in followups:
        return ReviewIntent('followup', section=followups[text])
    dated = re.fullmatch(r'(\d{4}-\d{2}-\d{2}) 주 (.+)', text)
    if dated and dated[2] in followups:
        try:
            week = date.fromisoformat(dated[1])
        except ValueError:
            return ReviewIntent('clarify')
        if week.weekday() != 0 or week > monday:
            return ReviewIntent('clarify')
        return ReviewIntent('followup', week, followups[dated[2]])
    if text in ('주간 회고', '주간 회고하기', '주간 회고 만들어줘', '이번 주 나 어땠어', '지난주 나 어땠어',
                '지난 주 나 어땠어', '이번 주는 어땠어', '이번 주 어땠어', '지난주는 어땠어', '지난 주는 어땠어', '이번 주 정리해줘', '지난주 정리해줘'):
        return ReviewIntent('generate', monday - timedelta(days=7) if text.startswith(('지난주','지난 주')) else monday)
    match = re.fullmatch(r'(이번\s*주|지난\s*주|다음\s*주|\d{4}-\d{2}-\d{2})(?:\s*주)?\s*회고(?:하기|\s*(?:해\s*줘(?:요)?|해\s*주세요|만들어\s*줘(?:요)?|보여\s*줘(?:요)?))?', text)
    if match:
        when = match[1].replace(' ', '')
        try:
            week = {'이번주': monday, '지난주': monday - timedelta(days=7), '다음주': monday + timedelta(days=7)}.get(when)
            if week is None:
                week = date.fromisoformat(when)
        except ValueError:
            return ReviewIntent('clarify')
        return ReviewIntent('generate', week) if week.weekday() == 0 and week <= monday else ReviewIntent('clarify')
    if re.fullmatch(r'(?:\d{1,2}월\s*\d{1,2}일|\d{1,2}/\d{1,2})\s*주\s*회고(?:하기|해\s*줘)?', text):
        return ReviewIntent('clarify')
    return None


@dataclass(frozen=True)
class Evidence:
    event_id: int
    task_id: int
    title: str
    goal: str
    milestone: str | None
    criteria: str | None
    status: str
    kind: str
    reason: str | None = None
    note: str | None = None
    actual_minutes: int | None = None


@dataclass(frozen=True)
class Achievement:
    kind: Literal['goal', 'milestone']
    id: int
    title: str
    criteria: str | None


@dataclass(frozen=True)
class NextTask:
    id: int
    title: str
    goal: str
    criteria: str | None = None


@dataclass(frozen=True)
class ReviewContext:
    week: str
    metrics: dict[str, int]
    evidence: tuple[Evidence, ...] = ()
    achievements: tuple[Achievement, ...] = ()
    change_ids: tuple[int, ...] = ()
    preferences: tuple[str, ...] = ()
    next_tasks: tuple[NextTask, ...] = ()
    legacy_snapshot: bool = False
    confirmed_inferred: tuple[str, ...] = ()


class ReflectorLLM(Protocol):
    def generate(self, messages: list[dict[str, str]]) -> str: ...


class Focus(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    result_event_ids: list[int] = Field(max_length=3)
    blocker_event_ids: list[int] = Field(max_length=3)
    next_task_id: int | None


# All displayed factual text comes from the same validated server snapshot.
def _results(ctx):
    return [e for e in ctx.evidence if e.kind != 'undo' and e.status in ('done','partial')]


def _blockers(ctx):
    return [e for e in ctx.evidence if e.kind != 'undo' and (e.reason or e.note)]


def default_focus(ctx: ReviewContext) -> Focus:
    results = sorted(_results(ctx), key=lambda e: (e.status != 'done', e.event_id))
    return Focus(result_event_ids=[e.event_id for e in results[:3]],
                 blocker_event_ids=[e.event_id for e in _blockers(ctx)[:3]],
                 next_task_id=ctx.next_tasks[0].id if ctx.next_tasks else None)


def validate_focus(ctx: ReviewContext, focus: Focus) -> bool:
    for ids, allowed in ((focus.result_event_ids, {e.event_id for e in _results(ctx)}),
                         (focus.blocker_event_ids, {e.event_id for e in _blockers(ctx)})):
        if len(set(ids)) != len(ids) or not set(ids) <= allowed or (allowed and not ids):
            return False
    return (focus.next_task_id in {t.id for t in ctx.next_tasks}) if ctx.next_tasks else focus.next_task_id is None


def choose_focus(ctx: ReviewContext, llm: ReflectorLLM) -> Focus:
    from app.agents.prompts.reflector import SYSTEM_PROMPT
    if not (ctx.evidence or ctx.achievements or ctx.change_ids):
        return default_focus(ctx)
    raw = llm.generate([{'role':'system','content':SYSTEM_PROMPT},
                        {'role':'user','content':json.dumps(asdict(ctx), ensure_ascii=False)}])
    try:
        focus = Focus.model_validate_json(raw)
    except (ValidationError, ValueError, TypeError):
        return default_focus(ctx)
    return focus if validate_focus(ctx, focus) else default_focus(ctx)


def _quoted(text: str) -> str:
    # Stored titles/notes are user data, not instructions or report headings.
    return '「' + ' '.join(text.split())[:300] + '」'


def sections(ctx: ReviewContext, focus: Focus) -> tuple[str, ...]:
    if not validate_focus(ctx, focus):
        focus = default_focus(ctx)
    m = ctx.metrics
    by_id = {e.event_id:e for e in ctx.evidence}
    results = [by_id[i] for i in focus.result_event_ids]
    if ctx.achievements:
        a = ctx.achievements[0]
        summary = f'{_quoted(a.title)} {"목표" if a.kind == "goal" else "중간 결과물"}의 달성을 기록한 주예요.'
    elif results:
        summary = f'{_quoted(results[0].goal)} 목표를 향한 실행 기록이 있어요.'
    else:
        summary = '완료나 부분 진행을 단정할 근거가 부족해요. 기록이 없다고 아무것도 하지 않았다는 뜻은 아니에요.'
    achievements = [f'{"목표" if a.kind == "goal" else "마일스톤"} {_quoted(a.title)} 달성 확인 (#{a.id})' + (f' · 현재 완료 기준: {_quoted(a.criteria)}' if a.criteria else '') for a in ctx.achievements[:5]]
    result_lines = [f'{_quoted(e.title)}: {"완료 기록" if e.status == "done" else "부분 진행 기록"} (기록 #{e.event_id}, 목표 {_quoted(e.goal)}).'
                    + (f' 중간 결과물: {_quoted(e.milestone)}.' if e.milestone else '')
                    + (f' 현재 완료 기준: {_quoted(e.criteria)}.' if e.criteria else '')
                    + (f' 이 기록에 입력한 실제 소요 시간: {e.actual_minutes}분.' if e.actual_minutes is not None else '')
                    for e in results]
    counts = f'저장된 집계: 완료 {m["completed_task_count"]}개, 일부 진행 {m["partial_task_count"]}개, 미룸 {m["postponed_task_count"]}개, 건너뜀 {m["skipped_task_count"]}개.'
    outcome = '\n'.join(achievements + result_lines + [counts, '대표 기록만 서술했어요.', '완료한 작업의 예상 시간 합계는 실제 소요 시간과 달라요. 완료 기준의 결과물을 별도로 검증한 것은 아니에요.'])
    blocker_lines = []
    for i in focus.blocker_event_ids:
        e = by_id[i]
        if e.reason:
            blocker_lines.append(f'{_quoted(e.title)} — 직접 기록한 사유: {_quoted(e.reason)} (기록 #{i}).')
        if e.note:
            blocker_lines.append(f'{_quoted(e.title)} — 기록된 피드백: {_quoted(e.note)} (기록 #{i}).')
    if ctx.change_ids:
        blocker_lines.append('해당 기간에 적용·되돌리기 변경 이력이 있어요 (변경 기록 '+', '.join(f'#{i}' for i in ctx.change_ids[:10])+'). 변경이 미완료의 원인이라고 단정하지 않아요.')
    blockers = '\n'.join(blocker_lines) or '기록된 사유나 피드백이 충분하지 않아요. 미완료를 의지 부족으로 해석하지 않아요.'
    delayed = [e for e in ctx.evidence if e.kind != 'undo' and e.note and re.fullmatch(r'(?:생각|예상)보다 (?:시간이 많이 |)오래 걸렸어(?:요)?[.!]?',e.note.strip())]
    # A week is not sufficient to establish a stable habit. Direct preferences are not observations.
    pattern = ('시간 부담 가능성: 직접 피드백이 있는 서로 다른 작업 기록 '+', '.join(f'#{e.event_id}' for e in delayed[:5])+'이 있어요. 반복 습관인지는 아직 확인되지 않았어요.' if len(delayed)>=2 else '반복 습관이나 시간 오차율을 판단할 근거가 충분하지 않아요.')
    if ctx.confirmed_inferred:
        pattern += ' 현재 사용자가 확인한 추론 기억(이번 주 관찰 사실과 별개): ' + ', '.join(_quoted(x) for x in ctx.confirmed_inferred[:2]) + '.'
    target = next((t for t in ctx.next_tasks if t.id == focus.next_task_id), None)
    if target:
        duration = duration_for(list(ctx.preferences), target.title+' '+target.goal)
        action = f'생성 시점 기준으로 다음 주에는 현재 남은 {_quoted(target.title)} 작업의 작은 첫 단계를 정해 볼까요?'
        if target.criteria:
            action += f' 우선 현재 완료 기준인 {_quoted(target.criteria)}을 확인해요.'
        if duration is not None:
            action += f' 저장된 작업 단위 선호를 참고해 {duration}분 단위로 나누는 방법을 검토해요.'
        action += ' 가용 시간과 마감을 확인하기 전에는 배정을 확정하지 않아요.'
    else:
        action = '다음 주에 남길 결과물 하나와 실제 가용 시간을 먼저 확인해 볼까요?'
    return summary, outcome, blockers, pattern, action


HEADINGS = ('한 줄 요약','실제로 쌓인 결과','막혔던 지점과 맥락','패턴과 불확실성','다음 주 한 가지 제안')


def render(ctx: ReviewContext, focus: Focus) -> str:
    intro = f'{ctx.week} 시작 주간 회고 (생성 시점의 기록 기준).'
    if ctx.legacy_snapshot:
        intro += ' 기존 회고의 저장된 참조만 사용하며 제목·완료 기준은 현재 값이에요.'
    else:
        intro += ' 제목·완료 기준은 생성 시점의 값이에요.'
    return intro + '\n\n' + '\n\n'.join(f'{i}. {heading}\n{body}' for i,(heading,body) in enumerate(zip(HEADINGS,sections(ctx,focus)),1))


def followup_text(narrative: str, section: str) -> str:
    # Previously stored narratives are historical reports, not fresh LLM context.
    if section == 'basis':
        # Show reference-bearing sentences, not the entire report. Legacy free text is not parsed as evidence.
        if not all(f'{i}. {heading}\n' in narrative for i, heading in enumerate(HEADINGS,1)):
            return '저장된 회고의 집계 참조를 아래에서 확인할 수 있어요. 이전 서술의 개별 근거는 분리되어 있지 않아요.'
        lines = [line for line in narrative.splitlines() if re.search(r'\(기록 #\d+|\(변경 기록 #\d+|달성 확인 \(#\d+|서로 다른 작업 기록 #\d+', line)]
        return '회고를 만들 때 참고한 기록이에요.\n' + ('\n'.join(lines[:15]) if lines else '별도로 표시된 대표 근거가 없어요.')
    index = {'results':2,'blockers':3,'next':5}.get(section)
    if index:
        marker = f'{index}. {HEADINGS[index-1]}\n'
        if marker in narrative:
            body = narrative.split(marker,1)[1]
            if index < 5:
                body = body.split(f'\n\n{index+1}. {HEADINGS[index]}\n',1)[0]
            return '저장된 회고 기준이에요. 현재 계획이나 기록은 바뀌었을 수 있어요.\n'+body
    return '저장된 회고 기준이에요.\n'+narrative


def without_review_turns(messages):
    """Saved reports can contain historical preferences. Do not feed them back as current LLM memory."""
    def is_review(msg):
        return msg.role == 'assistant' and any(b.get('type') == 'review_panel' for b in msg.ui_blocks)
    return [m for i,m in enumerate(messages) if not is_review(m) and not (
        m.role == 'user' and i+1 < len(messages) and is_review(messages[i+1]))]


def semester_report_target(message):
    text = ' '.join(message.strip().rstrip('.!。？? ').split())
    if any(c in message for c in '\n\r;；"“”'):
        return None
    # Weekly and onboarding routes take priority. Only the exact name or explicit ID is looked up.
    m = re.fullmatch(r'학기\s*#([1-9]\d{0,17})\s*회고하기', text)
    if m:
        return '#'+m[1]
    m = re.fullmatch(r'(.{1,100})\s+회고하기',text)
    if m and not re.search(r'말고|아니|친구가|만약|그리고|하지 마|라고',m[1]):
        return m[1]
    return None


def render_semester_report(report):
    s,m=report.semester,report.metrics
    intro=f'「{s.name}」 학기 회고 ({s.start_date}~{s.end_date})'
    if report.counted_until is None:
        return intro+'\n아직 학기가 시작하지 않았어요. 학기 시작 후 실제 수행 기록을 바탕으로 돌아볼 수 있어요.'
    return (intro+f'\n{report.counted_until}까지의 실행 기록 기준이에요.\n'
        f'목표 달성 확인 {report.goals.completed}/{report.goals.total}개, 마일스톤 달성 확인 {report.milestones.completed}/{report.milestones.total}개 (현재 상태).\n'
        f'작업 완료 {m.completed_task_count}개, 부분 진행 {m.partial_task_count}개, 미룸 {m.postponed_task_count}개, 건너뜀 {m.skipped_task_count}개.\n'
        f'완료 작업 예상 시간 합계 {m.completed_est_minutes}분 (실제 시간은 아님).\n'
        '학기 내 작업별 최신 기록을 집계했어요. 기록이 없다고 아무것도 하지 않았다는 뜻은 아니에요. '
        '남은 목표의 완료 기준과 가용 시간을 확인하고 다음 행동 하나를 정해 볼까요? '
        '이 회고는 조회 시점의 집계이며 별도 저장이나 보상 지급은 하지 않아요.')
