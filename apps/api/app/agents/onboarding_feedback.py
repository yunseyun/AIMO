"""Narrow, deterministic onboarding repairs. Inferred dates are review-card data only."""
from calendar import monthrange
from datetime import date
import re
from uuid import uuid4

from app.agents.goal_schemas import GoalCandidate, GoalSettingState, GoalQuestionResponse, GoalClarificationResponse
from app.agents.schemas import MessageResponse


_RELATIVE = re.compile(r'(?:(?:이번|현재)\s*)?(?:학기|방학|겨울방학|여름방학)(?:\s*이|가|의)?\s*(?:끝(?:나기\s*전|날|나는\s*날)?|종료일|마지막\s*날)\s*(?:까지)?')
_DATE = re.compile(r'(?:(\d{2}|\d{4})\s*년\s*)?(\d{1,2})\s*월\s*(?:(\d{1,2})\s*일|말)\s*(?:까지)?')


def deadline_answer(message, semester, today):
    """Return (matched, valid date). A matching but impossible date requires clarification."""
    text = re.sub(r'^기한\s*[:：]\s*', '', message.strip().rstrip('.!。 '))
    if _RELATIVE.fullmatch(text):
        # Do not map a named season to a different semester.
        if ('겨울방학' in text and '겨울방학' not in semester.name.replace(' ', '')) or ('여름방학' in text and '여름방학' not in semester.name.replace(' ', '')):
            return True, None
        return True, semester.end_date if semester.end_date >= today else None
    iso = re.fullmatch(r'(\d{4}-\d{2}-\d{2})(?:\s*까지)?',text)
    if iso:
        try:
            d=date.fromisoformat(iso[1])
        except ValueError:
            return True,None
        return True,d if d>=max(today,semester.start_date) else None
    m = _DATE.fullmatch(text)
    if not m:
        return False, None
    year, month, day = m.groups()
    month = int(month)
    if not 1 <= month <= 12:
        return True, None
    years = [int(year) + (2000 if len(year)==2 else 0)] if year else range(semester.start_date.year, semester.end_date.year+1)
    candidates = []
    for y in years:
        try:
            d = date(y, month, int(day) if day else monthrange(y,month)[1])
        except ValueError:
            continue
        if d >= max(today,semester.start_date) and (year or d <= semester.end_date):
            candidates.append(d)
    return True, candidates[0] if len(candidates)==1 else None


def ready(context):
    return bool(context.state.candidates) and context.previous_question is None and all(not c.required_missing_fields() for c in context.state.candidates)


def goal_question(state, candidate, field):
    from app.agents.goal_state import GoalConversationContext
    text = {'title':'어떤 목표를 추가하고 싶어요?', 'completion_criteria':'어떤 결과물이 있으면 목표를 달성했다고 판단할 수 있을까요?', 'deadline':'언제까지 달성하고 싶어요? 미정이라면 그렇게 알려 주세요.'}[field]
    content = (f'{candidate.title}: ' if candidate.title else '') + text
    q = GoalQuestionResponse(content=content,state=state,candidate_id=candidate.candidate_id,field=field)
    return MessageResponse(content=content), GoalConversationContext(state=state,previous_question=q)


def contextual_goal_turn(message, context, semester, today):
    from app.agents.goal_state import GoalConversationContext
    text = ' '.join(message.strip().rstrip('.!。 ').split())
    if re.fullmatch(r'목표(?:를)?\s*추가하고\s*싶어(?:요)?',text):
        if context.state.candidates and not ready(context):
            for c in context.state.candidates:
                if c.required_missing_fields():
                    response,updated=goal_question(context.state,c,c.required_missing_fields()[0])
                    return response.model_copy(update={'content':'먼저 수집 중인 목표 정보를 마저 알려주세요. '+response.content}),updated
            return MessageResponse(content='현재 목표를 먼저 확인해 주세요. 기존 목표 정보는 유지했어요.'),context
        candidate = GoalCandidate(candidate_id=f'goal-{uuid4().hex}')
        state = GoalSettingState(candidates=[*context.state.candidates,candidate])
        return goal_question(state,candidate,'title')
    q = context.previous_question
    if semester is None:
        return None
    if isinstance(q,GoalQuestionResponse) and q.field=='deadline':
        target = q.candidate_id
    elif isinstance(q,GoalClarificationResponse) and len(context.state.candidates)==1 and context.state.candidates[0].required_missing_fields()==['deadline']:
        target = context.state.candidates[0].candidate_id
    else:
        return None
    matched, deadline = deadline_answer(message,semester,today)
    if not matched:
        return None
    if deadline is None:
        return MessageResponse(content=f'등록된 학기({semester.start_date}~{semester.end_date})와 맞는 정확한 기한을 연도·월·일로 알려주세요. 미정이라고 답해도 돼요.'),context
    candidates = [GoalCandidate.model_validate({**c.model_dump(),'deadline':deadline,'deadline_status':'specified'}) if c.candidate_id==target else c for c in context.state.candidates]
    state = GoalSettingState(candidates=candidates)
    prefix = f'목표 기한을 {deadline.isoformat()}로 해석했어요. 최종 카드에서 확인해 주세요. '
    for c in candidates:
        missing=c.required_missing_fields()
        if missing:
            response, updated=goal_question(state,c,missing[0])
            return MessageResponse(content=prefix+response.content),updated
    return MessageResponse(content=prefix),GoalConversationContext(state=state,draft_presented=True)


def missing_week(snapshot):
    return next((w for w in snapshot.weeks if w.availability_confirmed is not True or w.available_minutes is None),None) if snapshot else None


def availability_question(week):
    suggestion = f'설정/지난주 기준 제안은 {week.available_minutes}분이지만 아직 이 주차에 확정되지 않았어요. ' if week.available_minutes is not None else '아직 이 주의 가용 시간이 없어요. '
    return f'가용 시간 확인: {week.week_start.isoformat()} 시작 주. '+suggestion+f'이 주에 실제로 사용할 수 있는 시간을 알려주세요. 예: {week.week_start.isoformat()} 가용 시간: 8시간 (또는 8시간). 목표·완료 기준·기한은 유지했어요. 아직 계획은 저장하지 않았어요.'


def bare_minutes(message):
    m=re.fullmatch(r'(?:일주일에\s*|주당\s*)?(\d{1,5})\s*(시간|분)(?:\s*(?:정도|이야|이에요|입니다))?[.!。]?',message.strip())
    if not m:
        return None
    n=int(m[1])*(60 if m[2]=='시간' else 1)
    return n if n<=10080 else None


def plan_retry(message):
    return bool(re.fullmatch(r'(?:계획\s*(?:다시\s*생성(?:해\s*줘)?|짜\s*줘|만들어\s*줘)|뭘\s*확인해|무슨\s*정보가\s*부족해)[.!?。？ ]*',message.strip()))
