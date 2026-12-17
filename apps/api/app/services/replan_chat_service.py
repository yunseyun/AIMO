"""B1 재계획 초안 작성. 호출자가 사용자 잠금/트랜잭션을 유지한다."""
from datetime import date, timedelta
import re

from app.agents.replan_chat import (
    AUTO_REASON, AvailabilityIntent, ChangeIntent, ClarifyIntent, RefreshIntent,
    ReplanCandidate, choose_postponements,
)
from app.agents.task_chat import normalized_target, task_block, task_ref
from app.repositories import availability_repository, conversation_repository, goal_repository, proposal_repository, task_repository
from app.errors import NotFoundError
from app.agents.adjuster import AdjusterContext, AdjusterTask, AdjusterRecommendation, validate_selection
from app.schemas.conversation import UiBlock
from app.schemas.proposal import ChangeIn, ProposalCreate
from app.services import planning_service, proposal_service


async def _refresh_week(db, user_id, conv, intent, today):
    week = today - timedelta(days=today.weekday())
    previous = (await proposal_repository.get(db, user_id, conv.pending_proposal_id)
                if intent.use_previous_week and conv is not None and conv.pending_proposal_id is not None else None)
    if previous is not None:
        if not previous.reason.startswith(AUTO_REASON):
            return None
        week = previous.week_start
    return week


async def _adjuster_context(db, user_id, week, available):
    # 읽기 전용. 제안 가용 시간 행을 만들지 않는다.
    if available is None:
        row = await availability_repository.get_week(db, user_id, week)
        if row is None or not row.confirmed:
            return None
        available = row.minutes
    load_tasks = await task_repository.list_week_load_tasks(db, user_id, week)
    remaining = planning_service.remaining_minutes((t.est_minutes, t.status, t.progress_percent) for t in load_tasks)
    if remaining <= available:
        return None
    goals = {g.id: g for g in await goal_repository.list_goals(db, user_id) if g.status == 'active'}
    milestones = {}
    for gid in sorted({t.goal_id for t in load_tasks if t.goal_id in goals}):
        milestones.update({m.id: m.title for m in await goal_repository.list_milestones(db, gid)})
    tasks = tuple(AdjusterTask(t.id, t.title, goals[t.goal_id].title,
        goals[t.goal_id].deadline.isoformat() if goals[t.goal_id].deadline else None,
        milestones.get(t.milestone_id), t.est_minutes, t.status, t.progress_percent)
        for t in load_tasks if t.goal_id in goals)
    return AdjusterContext(week, available, remaining, tasks)


async def get_adjuster_context(db, user_id, conversation_id, intent, today):
    """B2 읽기 계약: 소유권 검사 후 DB 트랜잭션을 닫고 값 객체만 반환."""
    async with db.begin():
        conv = None
        if conversation_id is not None:
            conv = await conversation_repository.get(db, user_id, conversation_id)
            if conv is None:
                raise NotFoundError('대화를 찾을 수 없습니다.')
        if isinstance(intent, AvailabilityIntent) and intent.minutes is not None:
            return await _adjuster_context(db, user_id, intent.week, intent.minutes)
        if isinstance(intent, RefreshIntent):
            week = await _refresh_week(db, user_id, conv, intent, today)
            if week is not None:
                return await _adjuster_context(db, user_id, week, None)
        return None


async def _auto(db, user_id, week, prefix, *, use_adjuster=False, recommendation=None):
    figures, row = await planning_service.load_figures(db, user_id, week)
    text = prefix + f'{week.isoformat()} 주의 남은 작업은 {figures.remaining_minutes}분이에요.'
    if row is None or not row.confirmed:
        return text + ' 먼저 해당 주의 가용 시간을 확정해 주세요.', None
    if figures.feasible:
        note = ' 실제 가용 시간 안에 있어요.'
        if figures.load_status == 'using_buffer':
            note += ' 다만 일부 여유 시간을 사용해요.'
        return text + note + ' 작업 배정은 변경하지 않았어요.', None
    if use_adjuster:
        current = await _adjuster_context(db, user_id, week, row.minutes)
        if recommendation is None or current != recommendation.context:
            return text + ' 최신 계획을 다시 확인해야 해요. 계획 다시 조정해줘라고 요청해 주세요. 작업 배정은 변경하지 않았어요.', None
        if recommendation.task_ids is None or not validate_selection(current, recommendation.task_ids):
            return text + ' 안전한 AI 조정안을 만들지 못했어요. 다시 조정을 요청하거나 미룰 작업을 직접 알려주세요. 작업 배정은 변경하지 않았어요.', None
        ids = recommendation.task_ids
    else:
        active = await task_repository.list_active_chat_tasks(db, user_id)
        candidates = [ReplanCandidate(t.id, t.est_minutes, t.status, t.progress_percent)
                      for t in active if t.week_start == week]
        ids = choose_postponements(candidates, available=row.minutes, remaining=figures.remaining_minutes)
    if not ids:
        return text + ' 가용 시간을 초과해요. 미착수 작업만으로는 해소하기 어려워요. 미룰 작업이나 변경할 예상 시간을 알려주세요. 배정은 변경하지 않았어요.', None
    reason = AUTO_REASON + '실제 가용 시간을 초과하여 미착수 작업 일부를 미배정으로 보류하는 추천안입니다. 기한과 우선순위는 변경하지 않으며, 미룬 작업의 재배정이 필요합니다.'
    if use_adjuster:
        reason += ' AI가 목표 마감과 작업 맥락을 고려해 보류 후보를 추천했고 서버가 가용 시간을 검증했습니다.'
    proposal = await proposal_service.create_proposal_locked(db, user_id, week, ProposalCreate(
        week_start=week, reason=reason, changes=[ChangeIn(task_id=tid, action='postpone') for tid in ids]))
    # 서버의 영향 계산이 추천안과 일치하지 않으면 트랜잭션을 실패시킨다.
    if proposal.impact.after_proposal.feasible is not True:
        raise ValueError('자동 조정안이 실제 가용 시간을 초과합니다.')
    return text + ' 가용 시간을 초과해서 일부 미착수 작업을 미루는 조정안을 만들었어요. 승인 전에는 작업을 변경하지 않아요.', proposal


async def prepare_locked(db, user_id, conv, intent, today: date, *, use_adjuster=False, recommendation: AdjusterRecommendation | None = None):
    """content, ui_blocks, 가용 시간 기록 여부를 반환한다."""
    proposal = None
    blocks = []
    recorded = False
    if isinstance(intent, ClarifyIntent):
        content = '정확한 변경 내용을 한 가지씩 알려주세요. 예: 이번 주 가용 시간: 4시간 / 논문 읽기 미뤄줘. 아직 변경하지 않았어요.'
    elif isinstance(intent, AvailabilityIntent):
        if intent.minutes is None:
            row = await availability_repository.get_week(db, user_id, intent.week)
            if row is not None and row.confirmed and row.minutes % 2 == 0:
                content = f'기존 확정 시간은 {row.minutes}분이에요. 절반인 {row.minutes // 2}분이 맞나요? "{intent.week.isoformat()} 가용 시간: {row.minutes // 2}분"처럼 알려주세요. 아직 변경하지 않았어요.'
            else:
                content = '절반으로 줄어든 정확한 가용 시간을 분 또는 시간으로 알려주세요. 아직 변경하지 않았어요.'
        else:
            row = await availability_repository.get_week(db, user_id, intent.week)
            if row is None or not row.confirmed or row.minutes != intent.minutes:
                await planning_service.set_availability_locked(db, user_id, intent.week, intent.minutes, 'chat')
                recorded = True
            content, proposal = await _auto(db, user_id, intent.week, f'가용 시간 {intent.minutes}분을 확정했어요. ', use_adjuster=use_adjuster, recommendation=recommendation)
    elif isinstance(intent, RefreshIntent):
        week = await _refresh_week(db, user_id, conv, intent, today)
        if week is None:
            content = '변경된 계획을 기준으로 검토할 작업과 변경할 내용을 다시 알려주세요. 아직 변경하지 않았어요.'
        else:
            content, proposal = await _auto(db, user_id, week, '', use_adjuster=use_adjuster, recommendation=recommendation)
    elif isinstance(intent, ChangeIntent):
        tasks = await task_repository.list_active_chat_tasks(db, user_id)
        target = normalized_target(intent.target)
        if target in ('', '이거', '이 작업', '이 작업을', '그거', '그 작업', '그 작업을'):
            recent = await conversation_repository.list_messages(db, conv.id, limit=1)
            tid = (task_ref(recent[-1].ui_blocks) if recent and recent[-1].role == 'assistant'
                   and not recent[-1].content.startswith('어떤 작업인지 정확히 확인') else None)
            matched = [t for t in tasks if t.id == tid]
        elif re.fullmatch(r'작업\s*#\s*[1-9][0-9]{0,17}', target):
            matched = [t for t in tasks if t.id == int(target.split('#')[-1].strip())]
        else:
            matched = [t for t in tasks if target in (normalized_target(t.title), normalized_target(t.title) + '을', normalized_target(t.title) + '를')]
        if len(matched) != 1:
            options = (matched or [t for t in tasks if t.status in ('todo', 'partial')])[:10]
            blocks = [task_block(t.id) for t in options]
            content = '어떤 작업인지 정확히 확인하고 싶어요. 작업 제목 또는 작업 #ID와 변경 내용을 함께 알려주세요.'
        else:
            task = matched[0]
            if task.week_start is None or task.status not in ('todo', 'partial'):
                content = '이미 미배정되었거나 완료된 작업은 이 경로에서 조정할 수 없어요. 아직 변경하지 않았어요.'
            elif intent.kind == 'set_minutes' and task.est_minutes == intent.minutes:
                content = '이미 같은 예상 시간으로 설정되어 있어요. 변경하지 않았어요.'
            elif intent.kind == 'set_minutes' and intent.minutes > task.est_minutes:
                figures, row = await planning_service.load_figures(db, user_id, task.week_start)
                if row is None or not row.confirmed:
                    return '예상 시간을 늘리기 전에 해당 주의 가용 시간을 확정해 주세요. 아직 변경하지 않았어요.', [], False
                week_tasks = await task_repository.list_week_load_tasks(db, user_id, task.week_start)
                after = planning_service.remaining_minutes((intent.minutes if t.id == task.id else t.est_minutes, t.status, t.progress_percent) for t in week_tasks)
                if after > row.minutes:
                    return '예상 시간을 늘리면 실제 가용 시간을 초과해요. 다른 작업을 조정하거나 가용 시간을 확인해 주세요. 아직 변경하지 않았어요.', [], False
                proposal = await _explicit(db, user_id, task, intent)
                content = '예상 시간 변경 조정안을 만들었어요. 승인 전에는 변경하지 않아요.'
            else:
                proposal = await _explicit(db, user_id, task, intent)
                content = '작업 변경 조정안을 만들었어요. 승인 전에는 변경하지 않아요.'
    else:
        raise ValueError('지원하지 않는 재계획 요청')
    if proposal is not None:
        conv.pending_proposal_id = proposal.id
        blocks = [UiBlock(type='replan_card', ref={'proposal_id': proposal.id})]
        after = proposal.impact.after_proposal
        if after.feasible is False:
            content += ' 이 변경만으로는 가용 시간 초과가 남아요.'
        elif after.feasible is None:
            content += ' 가용 시간이 없어 변경 후 부하의 현실성을 확인할 수 없어요.'
        elif after.load_status == 'using_buffer':
            content += ' 변경 후에도 일부 여유 시간을 사용해요.'
    return content, blocks, recorded


async def _explicit(db, user_id, task, intent):
    change = ChangeIn(task_id=task.id, action=intent.kind, new_est_minutes=intent.minutes)
    return await proposal_service.create_proposal_locked(db, user_id, task.week_start, ProposalCreate(
        week_start=task.week_start, reason='사용자가 요청한 작업 미루기 또는 예상 시간 변경입니다. 승인 후에만 반영됩니다.', changes=[change]))
