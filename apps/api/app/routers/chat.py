
"""사용자 메시지를 AI Agent와 연결하는 Chat API."""

import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db.session import get_db
from app.deps import CurrentUserId

from app.agents.async_bridge import run_sync_agent
from app.agents.chat_runtime import build_chat_agent, build_goal_chat_agent, run_goal_chat_turn
from app.agents.chat_state import ChatAgentState
from app.agents.semester_setting import FIRST_QUESTION, SemesterCollection, collect_semester
from app.agents.goal_setting import BazeGoalSettingLLM, InvalidGoalLLMResponse
from app.errors import NotFoundError
from app.utils.time import today_kst
from app.agents.llm_client import LLMError
from app.agents.schemas import (
    MessageResponse,
    ErrorResponse,
)

from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ChatStartRequest,
    ChatStartResponse,
)

from app.services import conversation_service, semester_service, goal_onboarding_service
from app.agents.goal_card import build_card, planning_input
from app.agents.chat_availability import explicit_availability
from app.services import planning_service

from sqlalchemy.exc import SQLAlchemyError

router = APIRouter(
    prefix="/chat",
    tags=["chat"],
)

Db = Annotated[
    AsyncSession,
    Depends(get_db),
]

AppSettings = Annotated[
    Settings,
    Depends(get_settings),
]

HISTORY_LIMIT = 10

# ==================================================
# Chat 메시지 처리
# ==================================================

@router.post("", response_model=ChatResponse)
async def chat(
    data: ChatRequest,
    user_id: CurrentUserId,
    db: Db,
    settings: AppSettings,
):

    conversation_id = data.conversation_id
    followup_enabled = settings.enable_onboarding_followup and settings.enable_semester_onboarding

    # 구조화된 수집 필드의 내용에 실행/재계획 표현이 들어 있어도 업무 요청으로 오인하지 않는다.
    onboarding_field = (settings.enable_semester_onboarding or settings.enable_goal_chat) and bool(
        re.match(r"^(?:학기\s*이름|이름|시작일|종료일|목표|완료\s*기준|기한)\s*[:：]", data.message)
    )

    # 명시적 확정은 LLM 라우팅 전에 서버에서 처리한다.
    if data.action is not None:
        if not settings.enable_semester_onboarding:
            raise HTTPException(status_code=404, detail="학기 온보딩 실험 기능이 비활성화되어 있습니다.")
        if conversation_id is None:
            raise HTTPException(status_code=422, detail="초안의 conversation_id가 필요합니다.")
        try:
            if data.action.type in ("confirm_goal_draft", "revise_goal_draft"):
                if not settings.enable_goal_chat:
                    raise HTTPException(status_code=404, detail="목표 채팅 기능이 비활성화되어 있습니다.")
                handler = (conversation_service.confirm_goal_draft if data.action.type == "confirm_goal_draft"
                           else conversation_service.revise_goal_draft)
            elif data.action.type == "reject_onboarding_draft":
                handler = conversation_service.reject_onboarding_draft
            elif data.action.type == "revise_semester_draft":
                handler = conversation_service.revise_semester_draft
            else:
                handler = conversation_service.confirm_semester_draft
            extra = {"changes": data.action.changes} if data.action.type == "revise_semester_draft" else {}
            saved = await handler(db, user_id, conversation_id, data.action.draft_id, user_content=data.message, **extra)
        except SQLAlchemyError:
            raise HTTPException(status_code=500, detail="확정 저장 중 오류가 발생했습니다.") from None
        return ChatResponse(conversation_id=saved.conversation_id, message_id=saved.id,
                            content=saved.content, ui_blocks=saved.ui_blocks)

    # Only a reply to a server-issued onboarding availability question can resume planning.
    resumed = None
    if followup_enabled and settings.enable_goal_chat and not onboarding_field:
        resumed = await conversation_service.accept_onboarding_availability(db,user_id,conversation_id,data.message,today_kst())

    if settings.enable_review_chat and not onboarding_field and resumed is None:
        from app.agents.reflector import parse_review_turn, semester_report_target
        today = today_kst()
        review_intent = parse_review_turn(data.message, today)
        if review_intent is not None:
            try:
                saved = await conversation_service.review_chat_turn(db, user_id, conversation_id,
                    user_content=data.message, intent=review_intent, today=today, settings=settings)
            except SQLAlchemyError:
                raise HTTPException(status_code=500, detail="회고 저장 중 오류가 발생했습니다.") from None
            return ChatResponse(conversation_id=saved.conversation_id, message_id=saved.id,
                                content=saved.content, ui_blocks=saved.ui_blocks)

        semester_target = semester_report_target(data.message)
        if semester_target is not None:
            saved = await conversation_service.semester_report_chat_turn(db,user_id,conversation_id,user_content=data.message,target=semester_target)
            return ChatResponse(conversation_id=saved.conversation_id,message_id=saved.id,content=saved.content,ui_blocks=saved.ui_blocks)

    if settings.enable_memory_chat and not onboarding_field and resumed is None:
        from app.agents.learner import parse_memory_turn
        memory_intent = parse_memory_turn(data.message)
        if memory_intent is not None:
            try:
                saved = await conversation_service.memory_chat_turn(db, user_id, conversation_id,
                    user_content=data.message, intent=memory_intent)
            except SQLAlchemyError:
                raise HTTPException(status_code=500, detail="기억 처리 중 오류가 발생했습니다.") from None
            return ChatResponse(conversation_id=saved.conversation_id, message_id=saved.id,
                                content=saved.content, ui_blocks=saved.ui_blocks)

    if followup_enabled and not onboarding_field and resumed is None:
        from app.agents.goal_followup import goal_completion_target, is_semester_review
        target = goal_completion_target(data.message)
        review = is_semester_review(data.message)
        if target is not None or review:
            try:
                if target is not None:
                    saved = await conversation_service.goal_completion_turn(db, user_id, conversation_id,
                        user_content=data.message, target=target)
                else:
                    saved = await conversation_service.semester_review_turn(db, user_id, conversation_id,
                        user_content=data.message)
            except SQLAlchemyError:
                raise HTTPException(status_code=500, detail="목표·학기 확인 저장 중 오류가 발생했습니다.") from None
            return ChatResponse(conversation_id=saved.conversation_id, message_id=saved.id,
                                content=saved.content, ui_blocks=saved.ui_blocks)

    # S-03의 명시적 실행 기록 + 가용 시간 복합 발화는 두 사실을 함께 기록하고
    # 최신 부하를 기준으로 조정안만 생성한다. 두 기능이 모두 켜져 있어야 한다.
    if settings.enable_task_chat and settings.enable_replan_chat and not onboarding_field and resumed is None:
        from app.agents.task_chat import parse_progress_availability
        today = today_kst()
        compound = parse_progress_availability(data.message, today)
        if compound is not None:
            report, availability = compound
            try:
                saved = await conversation_service.task_chat_turn(
                    db, user_id, conversation_id, user_content=data.message, intent=report,
                    today=today, availability_intent=availability, followup_enabled=followup_enabled,
                )
            except SQLAlchemyError:
                raise HTTPException(status_code=500, detail="복합 실행 기록 중 오류가 발생했습니다.") from None
            return ChatResponse(conversation_id=saved.conversation_id, message_id=saved.id,
                                content=saved.content, ui_blocks=saved.ui_blocks)

    # 재계획 요청은 미루기 작업 보고 및 목표 라우팅보다 먼저 처리한다.
    if settings.enable_replan_chat and not onboarding_field and resumed is None:
        from app.agents.replan_chat import ClarifyIntent, parse_replan_turn, proposal_decision
        decision = proposal_decision(data.message)
        if decision is not None and conversation_id is not None:
            try:
                decided = await conversation_service.replan_decision_turn(db, user_id, conversation_id,
                    user_content=data.message, decision=decision)
            except SQLAlchemyError:
                raise HTTPException(status_code=500, detail="조정안 처리 중 오류가 발생했습니다.") from None
            if decided is not None:
                return ChatResponse(conversation_id=decided.conversation_id, message_id=decided.id,
                                    content=decided.content, ui_blocks=decided.ui_blocks)
        today = today_kst()
        intent = parse_replan_turn(data.message, today)
        if decision is not None and data.message.strip().startswith("조정안"):
            intent = ClarifyIntent(decision=True)
        if intent is not None:
            try:
                from app.agents.adjuster import AdjusterRecommendation, recommend
                from app.agents.planner import BazePlannerLLM, InvalidPlannerLLMResponse
                from app.services.replan_chat_service import get_adjuster_context
                mode = settings.ai_mode.strip().lower()
                if mode not in ('', 'mock', 'real'):
                    raise HTTPException(status_code=500, detail='지원하지 않는 AI 실행 모드입니다.')
                use_adjuster = mode == 'real'
                recommendation = None
                if use_adjuster:
                    context = await get_adjuster_context(db, user_id, conversation_id, intent, today)
                    if context is not None:
                        try:
                            recommendation = await run_sync_agent(recommend, context, data.message, BazePlannerLLM())
                        except (LLMError, InvalidPlannerLLMResponse):
                            # 명확한 가용 시간 사실은 모델 실패와 관계없이 기존 트랜잭션으로 기록한다.
                            recommendation = AdjusterRecommendation(context, None)
                saved = await conversation_service.replan_chat_turn(
                    db, user_id, conversation_id, user_content=data.message,
                    intent=intent, today=today, use_adjuster=use_adjuster, recommendation=recommendation,
                    followup_enabled=followup_enabled,
                )
            except SQLAlchemyError:
                raise HTTPException(status_code=500, detail="조정안 저장 중 오류가 발생했습니다.") from None
            return ChatResponse(conversation_id=saved.conversation_id, message_id=saved.id,
                                content=saved.content, ui_blocks=saved.ui_blocks)

    # 명시적 작업 보고는 LLM의 자유 텍스트 쓰기 도구가 아닌 서버의 제한된 경로로 처리한다.
    if settings.enable_task_chat and not onboarding_field and resumed is None:
        from app.agents.task_chat import parse_task_turn, needs_progress_clarification, TaskClarification
        today = today_kst()
        bare_missed = bool(re.fullmatch(r'못\s*했어(?:요)?[.!。 ]*',data.message.strip()))
        # A bare report has no target; never bind it to a previous task card.
        intent = TaskClarification() if bare_missed else parse_task_turn(data.message, today)
        if intent is None and needs_progress_clarification(data.message):
            suggestion = None
            if settings.ai_mode.strip().lower() == 'real':
                from app.agents.progress_interpreter import suggest_report
                from app.agents.planner import BazePlannerLLM, InvalidPlannerLLMResponse
                try:
                    # 대화 소유권 확인 후 모델 호출. 어떤 모델 후보도 자동 저장하지 않는다.
                    if conversation_id is not None:
                        await conversation_service.get_agent_state(db, user_id, conversation_id)
                    suggestion = await run_sync_agent(suggest_report, data.message, today, BazePlannerLLM())
                except (LLMError, InvalidPlannerLLMResponse):
                    pass
            intent = TaskClarification(suggestion)
        if intent is not None:
            try:
                saved = await conversation_service.task_chat_turn(
                    db, user_id, conversation_id, user_content=data.message, intent=intent,
                    followup_enabled=followup_enabled, today=today,
                )
            except SQLAlchemyError:
                raise HTTPException(status_code=500, detail="작업 기록 중 오류가 발생했습니다.") from None
            return ChatResponse(conversation_id=saved.conversation_id, message_id=saved.id,
                                content=saved.content, ui_blocks=saved.ui_blocks)

    # ----------------------------------------------
    # 1. 기존 대화의 소유권 확인
    # ----------------------------------------------


    history: list[dict[str, str]] = []
    state = None
    state_version = None

    if settings.enable_goal_chat or settings.enable_semester_onboarding:
        try:
            if conversation_id is None:
                state = ChatAgentState()
                state_version = 0
            else:
                snapshot = await conversation_service.get_agent_state(db, user_id, conversation_id)
                state = ChatAgentState.from_storage(snapshot.agent_state)
                state_version = snapshot.state_version
        except (ValidationError, TypeError, ValueError):
            # 손상되거나 지원하지 않는 상태를 조용히 초기화하지 않는다.
            raise HTTPException(status_code=500, detail="대화 상태를 복원할 수 없습니다.") from None

    if resumed is not None and state_version != resumed[0]:
        from app.errors import ConflictError
        raise ConflictError('가용 시간을 확인하는 중 대화가 변경됐어요. 계획을 다시 생성해 주세요.')

    if conversation_id is not None:

        previous_messages = (
            await conversation_service.list_messages(
                db,
                user_id,
                conversation_id,
                limit=HISTORY_LIMIT,
            )
        )

        from app.agents.learner import without_memory_turns
        from app.agents.reflector import without_review_turns
        previous_messages = without_memory_turns(without_review_turns(previous_messages))
        history = [
            {
                "role": msg.role,
                "content": msg.content,
            }
            for msg in previous_messages
        ]


    # 2. 학기 수집 경로 (업무 저장은 위 명시적 action에서만 수행한다)
    next_state = None
    collecting = False
    if settings.enable_semester_onboarding:
        try:
            current = await semester_service.get_current_semester(db, user_id)
        except NotFoundError:
            current = None
            collecting = True
        if followup_enabled:
            from app.agents.goal_state import GoalConversationContext
            sid = current.id if current else None
            if resumed is not None and sid != state.goal_semester_id:
                from app.errors import ConflictError
                raise ConflictError('가용 시간을 확인하는 중 학기가 변경됐어요. 최신 학기를 확인해 주세요.')
            if sid is None or state.goal_semester_id not in (None, sid) or (
                state.goal_semester_id is None and bool(state.goal_context.state.candidates) and state.goal_draft is None
            ) or (
                state.goal_draft is not None and state.goal_draft.snapshot.semester_id != sid
            ):
                state = state.model_copy(update={"goal_context": GoalConversationContext(), "goal_draft": None, "onboarding_availability_week": None})
            state = state.model_copy(update={"goal_semester_id": sid})
            if current is not None:
                state = state.model_copy(update={"semester_collection": None})
    availability = (explicit_availability(data.message, today_kst())
                    if settings.enable_goal_chat and settings.enable_semester_onboarding and not collecting else None)
    if availability is not None and resumed is None:
        week, minutes = availability
        # 명시된 사실은 계획 승인과 분리한다. 기존 B1 서비스가 기록·버전을 갱신한다.
        await planning_service.set_availability(db, user_id, week, minutes, "chat")
        response = MessageResponse(content=f"{week.isoformat()} 주의 가용 시간 {minutes}분을 기록했어요. 계획이 필요하면 '계획 다시 생성'이라고 말해 주세요.")
        next_state = state.model_copy(update={"goal_draft": None,
            "goal_context": state.goal_context.model_copy(update={"pending_plan": None})}).to_storage()
    elif collecting:
        try:
            mode = settings.ai_mode.strip().lower()
            if mode not in ("", "mock", "real"):
                raise LLMError("지원하지 않는 AI 실행 모드입니다.")
            llm = BazeGoalSettingLLM() if mode == "real" else None
            response, semester = await run_sync_agent(
                collect_semester, data.message, state.semester_collection or SemesterCollection(),
                reference_date=today_kst(), llm=llm,
            )
            next_state = state.model_copy(update={"semester_collection": semester, "semester_review": None}).to_storage()
        except (ValidationError, InvalidGoalLLMResponse, LLMError):
            raise HTTPException(status_code=502, detail="학기 정보를 해석하지 못했습니다. 다시 시도해 주세요.") from None
    else:
        # 기존 일반 채팅 경로 및 목표 대화 실험 경로 유지
        try:
            builder = build_goal_chat_agent if settings.enable_goal_chat else build_chat_agent
            agent = builder(db=db, user_id=user_id, settings=settings, history=history)
        except LLMError:
            raise HTTPException(status_code=503, detail="AI 실행 설정을 확인해 주세요.") from None
        if settings.enable_goal_chat:
            today = today_kst()
            snapshot = (await goal_onboarding_service.get_snapshot(db, user_id, today)
                        if settings.enable_semester_onboarding else None)
            inputs = planning_input(snapshot) if snapshot else None
            # 목표 해석의 날짜는 실제 오늘, Planner의 날짜는 미래 학기 시작일 이상.
            # 확정 전 초안이 새 학기/변경된 맥락에서 오래되었으면 재검토가 필요하다.
            from app.agents.onboarding_feedback import contextual_goal_turn, prefer_weekly_capacity, ready, plan_retry, missing_week, availability_question
            if followup_enabled and current is not None:
                agent.goal_service.semester_context = {'name':current.name,'start_date':current.start_date.isoformat(),'end_date':current.end_date.isoformat()}
            direct = contextual_goal_turn(data.message,state.goal_context,current,today) if followup_enabled else None
            explaining = bool(re.fullmatch(r'(?:뭘\s*확인해|무슨\s*정보가\s*부족해)[.!?。？ ]*',data.message.strip()))
            if followup_enabled and ready(state.goal_context) and explaining and missing_week(snapshot) is None:
                direct = (MessageResponse(content='목표·완료 기준·기한과 필요한 주차의 가용 시간은 확인했어요. 계획 생성에 실패했다면 목표는 유지한 채 계획 다시 생성이라고 요청해 주세요.'),state.goal_context)
            elif followup_enabled and (resumed is not None or (ready(state.goal_context) and plan_retry(data.message))):
                direct = (MessageResponse(content='목표 정보를 유지했어요.'),state.goal_context.model_copy(update={'draft_presented':True,'pending_plan':None}))
            if direct is not None:
                response, goal_context = direct
            else:
                response, goal_context = await run_goal_chat_turn(
                    agent, data.message, user_id=user_id, context=state.goal_context,
                    reference_date=today, planning_input=inputs,
                    pending_plan_stale=(state.goal_draft is not None and state.goal_draft.snapshot != snapshot),
                )
            if isinstance(response, MessageResponse):
                # In the integrated flow a model's optional per-goal time question
                # must not block DB-backed weekly availability and draft creation.
                if (followup_enabled and snapshot is not None and direct is None
                    and getattr(goal_context.previous_question, 'content', None) == response.content):
                    capacity = prefer_weekly_capacity(goal_context)
                    if capacity is not None:
                        response, goal_context = capacity
                try:
                    draft = None
                    waiting_week = None
                    missing = missing_week(snapshot) if followup_enabled and goal_context.draft_presented else None
                    prefix = (resumed[1]+' ' if resumed else '') + (response.content+' ' if direct is not None and response.content.startswith(('목표 기한을', '목표에 참고할')) else '')
                    past = [c for c in goal_context.state.candidates if c.deadline is not None and snapshot and c.deadline < snapshot.reference_date] if followup_enabled and goal_context.draft_presented else []
                    if past:
                        response = MessageResponse(content='계획 시작일 '+str(snapshot.reference_date)+'보다 이른 기한이 있어요: '+', '.join(f'{c.title} ({c.deadline})' for c in past)+'. 목표 번호 또는 제목과 새 기한을 알려주세요. 목표 정보는 유지했고 아직 저장하지 않았어요.')
                        goal_context = goal_context.model_copy(update={'pending_plan':None,'draft_presented':False})
                    elif missing is not None:
                        waiting_week = missing.week_start
                        response = MessageResponse(content=availability_question(missing)+' '+prefix)
                        goal_context = goal_context.model_copy(update={'pending_plan':None,'draft_presented':False})
                    elif snapshot and goal_context.draft_presented:
                        # 목표 정보가 완성된 턴에서 계획 초안까지 자동 생성한다.
                        coach_context = goal_context
                        planner_response, planner_context = await run_sync_agent(agent._run_planner_turn,
                            user_id=user_id, context=coach_context, reference_date=snapshot.reference_date,
                            planning_input=inputs)
                        if isinstance(planner_response, ErrorResponse):
                            # Coach는 성공했다. 후속 Planner 실패로 마지막 사용자 답변까지
                            # 잃어버리지 않도록 검증된 목표 수집 상태만 저장한다.
                            # 미저장 계획/카드는 복원하지 않고 명시적 재생성을 안내한다.
                            goal_context = coach_context.model_copy(update={"pending_plan": None})
                            response = MessageResponse(content=response.content +
                                "\n\n목표 정보는 대화에 유지했지만 계획 생성에 실패했어요. "
                                "목표와 계획은 아직 확정 저장하지 않았어요. "
                                "'계획 다시 생성'이라고 말해 주세요.")
                        else:
                            response, goal_context = planner_response, planner_context
                    if isinstance(response, MessageResponse):
                        if snapshot and goal_context.pending_plan is not None:
                            if (state.goal_draft and state.goal_draft.snapshot == snapshot
                                and goal_context.pending_plan == state.goal_context.pending_plan):
                                # 자연어 확정만으로 저장하지 않는다. 기존 카드의 action을 사용한다.
                                draft = state.goal_draft
                                response = MessageResponse(content="최신 목표 카드의 확인 사항을 해결한 뒤 확정 버튼을 눌러 주세요. 조건이 변경되었다면 계획을 다시 생성해 주세요.")
                            else:
                                draft, block = build_card(goal_context.pending_plan, snapshot)
                                content = ("목표와 계획 초안을 정리했어요. 확인해 주세요." if block.ref["confirmable"]
                                           else "목표와 계획 초안이에요. 확정하기 전에 확인이 필요해요. "
                                                + " ".join(block.ref["confirmation_requirements"]))
                                if not any(g['tasks'] for g in block.ref['goals']):
                                    content += ' 이번 계획에 새 주간 작업이 배정되지 않았어요. 주차별 가용 시간과 작업 배정을 카드에서 확인해 주세요.'
                                if any(w["load_status"] == "using_buffer" for w in block.ref["weekly_load"]):
                                    content += " 일부 주차는 여유 시간을 사용해요."
                                response = MessageResponse(content=content, ui_blocks=[block])
                        if waiting_week is None and prefix and not response.content.startswith(prefix.strip()):
                            response = response.model_copy(update={'content':prefix+response.content})
                        next_state = state.model_copy(update={"goal_context": goal_context, "goal_draft": draft,
                            "onboarding_availability_week": waiting_week}).to_storage()
                except (ValidationError, TypeError, ValueError, KeyError):
                    raise HTTPException(status_code=502, detail="목표·계획 초안을 구성할 수 없습니다. 다시 시도해 주세요.") from None
        else:
            response = await run_sync_agent(agent.run, data.message, user_id=user_id)
        if next_state is None:
            state_version = None

    # ----------------------------------------------
    # 4. AI 실행 결과 검증
    # ----------------------------------------------

    if isinstance(response, ErrorResponse):

        llm_error_codes = {
            "LLM_REQUEST_ERROR",
            "LLM_SUMMARY_ERROR",
            "INVALID_LLM_RESPONSE",
            "INVALID_FINAL_RESPONSE",
        }

        status_code = (
            502
            if response.code in llm_error_codes
            else 500
        )

        raise HTTPException(
            status_code=status_code,
            detail=response.message,
        )

    if not isinstance(response, MessageResponse):

        raise HTTPException(
            status_code=500,
            detail="AI 응답 형식이 올바르지 않습니다.",
        )


    # ----------------------------------------------
    # 5. 대화 및 메시지 저장
    # ----------------------------------------------

    try:

        assistant_message = (
            await conversation_service.save_chat_turn(
                db,
                user_id,
                conversation_id,
                user_content=data.message,
                assistant_content=response.content,
                assistant_ui_blocks=response.ui_blocks,
                agent_state=next_state,
                expected_state_version=state_version,
                followup_enabled=followup_enabled, collecting_answer=collecting,
            )
        )

    except SQLAlchemyError:

        raise HTTPException(
            status_code=500,
            detail="대화 저장 중 오류가 발생했습니다.",
        ) from None

    # ----------------------------------------------
    # 6. 최종 API 응답 반환
    # ----------------------------------------------

    return ChatResponse(
        conversation_id=(
            assistant_message.conversation_id
        ),
        message_id=assistant_message.id,
        content=assistant_message.content,
        ui_blocks=assistant_message.ui_blocks,
    )


@router.post("/start", response_model=ChatStartResponse)
async def start_chat(data: ChatStartRequest, user_id: CurrentUserId, db: Db, settings: AppSettings):
    if not settings.enable_semester_onboarding:
        raise HTTPException(status_code=404, detail="학기 온보딩 실험 기능이 비활성화되어 있습니다.")
    try:
        await semester_service.get_current_semester(db, user_id)
        question = None
    except NotFoundError:
        question = FIRST_QUESTION
    cid, msg = await conversation_service.start_onboarding_chat(
        db, user_id, data.conversation_id, request_id=str(data.request_id), question=question,
        followup_enabled=settings.enable_onboarding_followup,
    )
    return ChatStartResponse(conversation_id=cid, assistant_message=ChatResponse(
        conversation_id=cid, message_id=msg.id, content=msg.content, ui_blocks=msg.ui_blocks,
    ) if msg is not None else None)
