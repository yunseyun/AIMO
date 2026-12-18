"""Read evidence via B1, generate outside a transaction, revalidate before saving.
Existing weekly metrics/references and rewards remain frozen and authoritative.
"""
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from fastapi import HTTPException
from app.agents.reflector import (Achievement, Evidence, NextTask, ReviewContext,
    choose_focus, default_focus, render)
from app.agents.learner import usable_preferences
from app.agents.async_bridge import run_sync_agent
from app.errors import ConflictError
from app.repositories import review_repository, user_repository, goal_repository, task_repository
from app.schemas.review import NarrativeIn, ReviewMetrics, ReviewOut
from app.services import review_service, memory_service
from app.utils.time import KST, today_kst


@dataclass(frozen=True)
class Snapshot:
    week: date
    review: ReviewOut | None
    context: ReviewContext | None
    references: tuple[tuple[int, int], ...] = ()
    version: int = 0


def validate_week(week: date, today: date):
    if week.weekday() != 0 or week > today or week <= date.min or week > date.max - timedelta(days=7):
        raise HTTPException(422, '오늘 이전 또는 이번 주의 월요일 날짜를 알려주세요.')


async def snapshot_locked(db, user_id, week, today):
    validate_week(week, today)
    existing = await review_repository.get_by_week(db, user_id, week)
    saved = review_service._out(existing) if existing is not None else None
    if saved is not None and saved.narrative is not None:
        return Snapshot(week, saved, None)
    version = await user_repository.get_plan_version(db, user_id)
    if saved is None:
        rows = list(await review_repository.list_week_events(db, user_id, week, min(today, week+timedelta(days=6))))
        metrics, refs = review_service.compute_metrics(rows)
        latest = {task.id: event for event, task in rows}
        # Non-completion reports (todo+reason/note) are evidence but do not change metrics.
        ids = [e.id for e in latest.values() if e.status != 'todo' or e.reason or e.note]
    else:
        metrics, refs = saved.metrics, saved.references
        ids = [r['event_id'] for r in refs]
    # Keep full B1 counts/references but bound the representative narrative input.
    records = await review_repository.list_evidence(db, user_id, sorted(set(ids), reverse=True)[:100])
    if saved is not None:
        allowed = {(r['task_id'],r['event_id']) for r in refs}
        records = [r for r in records if (r[1].id,r[0].id) in allowed]
    def brief(value):
        return value[:500] if value else None
    evidence = tuple(Evidence(e.id,t.id,t.title,g.title,m.title if m else None,brief(t.done_criteria),
        e.status,e.kind,brief(e.reason),brief(e.note),e.actual_minutes) for e,t,g,m in records)
    # Existing legacy snapshots have no frozen achievement/change-log references. Do not reconstruct them.
    achievements, change_ids = (), ()
    if saved is None:
        start = datetime.combine(week,time.min,KST).astimezone(UTC)
        end = datetime.combine(min(today,week+timedelta(days=6))+timedelta(days=1),time.min,KST).astimezone(UTC)
        goals, milestones = await review_repository.list_achievements(db,user_id,start,end)
        achievements = tuple(Achievement(kind,a.id,a.title,brief(a.completion_criteria)) for kind, items in
                             (('goal',goals[:10]),('milestone',milestones[:10])) for a in items)
        change_ids = await review_repository.list_change_ids(db,user_id,start,end)
    memories = await memory_service.list_usable_memories_locked(db,user_id)
    preferences = tuple(usable_preferences(memories))
    stated = set(usable_preferences([m for m in memories if m.kind == 'stated']))
    inferred = set(usable_preferences([m for m in memories if m.kind == 'inferred']))
    confirmed_inferred = tuple(p for p in preferences if p in inferred and p not in stated)
    next_week = (today - timedelta(days=today.weekday()))+timedelta(days=7)
    next_tasks = []
    for t in await task_repository.list_active_chat_tasks(db,user_id):
        if t.status not in ('todo','partial') or t.week_start not in (None,next_week):
            continue
        g = await goal_repository.get_goal(db,user_id,t.goal_id)
        if g is not None:
            next_tasks.append(NextTask(t.id,t.title,g.title,brief(t.done_criteria)))
        if len(next_tasks) >= 20:
            break
    context = ReviewContext(week.isoformat(),metrics.model_dump(),evidence,achievements,change_ids,
                            preferences,tuple(next_tasks), saved is not None, confirmed_inferred)
    return Snapshot(week,saved,context,tuple((r['task_id'],r['event_id']) for r in refs),version)


async def prepare(db,user_id,week,today):
    async with db.begin():
        await user_repository.lock_user(db,user_id)
        return await snapshot_locked(db,user_id,week,today)


async def generate(snapshot, settings):
    if snapshot.context is None:
        return snapshot.review.narrative
    context = snapshot.context
    mode = settings.ai_mode.strip().lower()
    if mode not in ('','mock','real'):
        raise HTTPException(500,'지원하지 않는 AI 실행 모드입니다.')
    focus = default_focus(context)
    if mode == 'real' and (context.evidence or context.achievements or context.change_ids):
        from app.agents.planner import BazePlannerLLM, InvalidPlannerLLMResponse
        from app.agents.llm_client import LLMError
        try:
            focus = await run_sync_agent(choose_focus,context,BazePlannerLLM())
        except (LLMError,InvalidPlannerLLMResponse):
            # Safe, grounded fallback; no partial state change or hallucinated LLM text.
            pass
    return render(context,focus)


async def finish_locked(db,user_id,snapshot,narrative,today):
    # Caller expires previous ORM identities before re-reading and holds the user lock.
    current = await snapshot_locked(db,user_id,snapshot.week,today)
    if current.review is not None and current.review.narrative is not None:
        # Concurrent identical request may already have completed; reuse its canonical snapshot.
        return current.review,False
    if current != snapshot:
        raise ConflictError('회고 생성 중 기록 또는 선호가 변경됐어요. 다시 요청해 주세요.')
    if current.review is not None:
        return await review_service.set_narrative_locked(db,user_id,current.review.id,NarrativeIn(narrative=narrative)),False
    refs = [{'task_id':t,'event_id':e} for t,e in current.references]
    return await review_service.create_weekly_review_locked(db,user_id,current.week,
        metrics=ReviewMetrics.model_validate(current.context.metrics),references=refs,narrative=narrative)


async def create_reflection(db,user_id,week,settings):
    today = today_kst()
    snap = await prepare(db,user_id,week,today)
    narrative = await generate(snap,settings)
    db.expire_all()
    async with db.begin():
        await user_repository.lock_user(db,user_id)
        return await finish_locked(db,user_id,snap,narrative,today)
