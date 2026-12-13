
"""B2-04 실제 BAZE 대화 및 Planner 품질 점검.

모든 일정과 사용자 정보는 테스트용이며 DB에 저장하지 않는다.
"""

import argparse
import json
import logging
import sys

from datetime import date, timedelta
from pathlib import Path

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1]),
)

from check_goal_chat import (
    CountedLLM,
    CountedAgentLLM,
)

from app.agents.goal_router import GoalRouter

from app.agents.goal_setting import GoalSettingService

from app.agents.goal_schemas import (
    GoalCandidate,
    GoalSettingState,
)

from app.agents.goal_state import GoalConversationContext

from app.agents.orchestrator import AgentOrchestrator

from app.agents.llm_client import LLMError

from app.agents.planner import (
    BazePlannerLLM,
    PlannerService,
)

from app.agents.planner_schemas import (
    GoalPlanDraft,
    MilestoneDraft,
    PlannerDraftResponse,
    TaskDraft,
    WeeklyPlanningContext,
)

from app.agents.planner_state import (
    PlannerTurnInput,
    PendingPlannerPlan,
    build_planner_request,
    render_planner_result,
)

from app.agents.planner_adjustment import (
    adjust_checked_draft,
)

from app.agents.tools.planner_capacity import (
    check_draft_capacity,
    CapacityCheckedDraft,
)

from app.agents.schemas import ErrorResponse

from app.agents.tools import create_mock_registry


# ==================================================
# 1. 테스트용 학기 및 사용자 설정
# ==================================================

USER_ID = "manual_test_user"

SEMESTER_START = date(2026, 9, 1)

SEMESTER_END = date(2026, 12, 31)

REFERENCE_DATE = date(2026, 9, 7)

WEEK_1 = REFERENCE_DATE

WEEK_2 = WEEK_1 + timedelta(weeks=1)


# ==================================================
# 2. 테스트용 가용 시간 시나리오
# ==================================================

PROFILES = {

    # 충분한 가용 시간
    "normal": [
        (480, True, 120),
        (360, True, 60),
    ],

    # 가용 시간 부족
    "tight": [
        (120, True, 90),
        (120, True, 60),
    ],

    # 가용 시간 미입력 및 미확정
    "unknown": [
        (None, None, 120),
        (360, False, 60),
    ],

    # 기존 작업만으로 이미 시간 초과
    "overload": [
        (120, True, 180),
        (360, True, 60),
    ],

    # 이번 주 가용 시간이 0분
    "zero": [
        (0, True, 0),
        (360, True, 60),
    ],
}


def make_planning_input(profile):

    weekly_context = []

    for week, values in zip(
        [WEEK_1, WEEK_2],
        PROFILES[profile],
    ):

        available, confirmed, remaining = values

        weekly_context.append(
            WeeklyPlanningContext(
                week_start=week,
                available_minutes=available,
                availability_confirmed=confirmed,
                remaining_minutes=remaining,
            )
        )

    return PlannerTurnInput(
        semester_start=SEMESTER_START,
        semester_end=SEMESTER_END,
        horizon_weeks=2,
        weekly_context=weekly_context,
        preferences=[
            "긴 작업은 가능한 경우 작은 단위로 나누기",
        ],
    )


# ==================================================
# 3. Planner 실제 API 호출 횟수 관리
# ==================================================

class CountedPlannerLLM:

    def __init__(self, budget):

        self.inner = BazePlannerLLM()

        self.budget = budget

    def generate(self, messages):

        if self.budget.calls >= self.budget.limit:

            raise LLMError(
                "수동 테스트 호출 한도에 도달했습니다."
            )

        self.budget.calls += 1

        return self.inner.generate(messages)


# ==================================================
# 4. 미리 준비된 목표 시나리오
# ==================================================

def make_seed_context(scenario):

    project = GoalCandidate(
        candidate_id="project-1",
        title="AI 웹 프로젝트 완성",
        completion_criteria=(
            "핵심 기능 3개가 동작하는 "
            "시연용 웹 프로젝트와 README 완성"
        ),
        deadline_status="specified",
        deadline=date(2026, 12, 20),
        priority="높음",
        current_level="Python 기초 학습 완료",
    )

    certificate = GoalCandidate(
        candidate_id="certificate-1",
        title="토익 850점 달성",
        completion_criteria=(
            "공식 토익 시험에서 850점 이상 획득"
        ),
        deadline_status="specified",
        deadline=date(2026, 12, 15),
        priority="보통",
        current_level="현재 모의고사 650점",
    )

    study = GoalCandidate(
        candidate_id="study-1",
        title="자연어처리 전공 공부",
        completion_criteria=(
            "RNN과 Transformer의 작동 원리를 설명하고 "
            "관련 연습 문제 20개 풀이 완료"
        ),
        deadline_status="undecided",
        priority="높음",
        current_level="기초 머신러닝 학습 완료",
    )

    candidates = {
        "project": [project],
        "certificate": [certificate],
        "study": [study],
        "multi": [project, certificate],
    }

    return GoalConversationContext(
        state=GoalSettingState(
            candidates=candidates[scenario],
        ),
        draft_presented=True,
    )


# ==================================================
# 5. 실제 LLM의 조정 기능 강제 테스트
# ==================================================

def run_forced_adjustment(planner_llm):
    """가상의 시간 초과 초안으로 실제 조정 기능을 점검."""

    context = make_seed_context("project")

    request = build_planner_request(
        context.state,
        make_planning_input("normal"),
        reference_date=REFERENCE_DATE,
    )

    # 의도적으로 시간 초과가 발생하도록 구성한다.
    draft = PlannerDraftResponse(
        type="planner_draft",

        plans=[
            GoalPlanDraft(
                candidate_id="project-1",

                milestones=[
                    MilestoneDraft(
                        title="기획 및 기술 검토 완료",
                        month_index=1,
                        completion_criteria="기능 명세 작성",
                    ),
                    MilestoneDraft(
                        title="핵심 기능 구현",
                        month_index=2,
                        completion_criteria="핵심 기능 동작",
                    ),
                    MilestoneDraft(
                        title="통합 및 테스트",
                        month_index=3,
                        completion_criteria="통합 테스트 수행",
                    ),
                    MilestoneDraft(
                        title="프로젝트 완성",
                        month_index=4,
                        completion_criteria="시연 및 README 완료",
                    ),
                ],

                tasks=[
                    TaskDraft(
                        title="유사 서비스 10개 조사",
                        est_minutes=300,
                        done_criteria="서비스 10개 비교표 작성",
                        milestone_index=0,
                        week_start=WEEK_1,
                    ),
                    TaskDraft(
                        title="프레임워크 후보 4개 비교",
                        est_minutes=200,
                        done_criteria="기술 비교표 작성",
                        milestone_index=0,
                        week_start=WEEK_1,
                    ),
                ],
            ),
        ],

        confirmation_items=[],

        notes=[],
    )

    initial = check_draft_capacity(
        request,
        draft,
        user_id=USER_ID,
    )

    if not isinstance(initial, CapacityCheckedDraft):

        print("최초 시간 검증 실패")

        return

    print("\n[강제 조정 테스트]")

    print("이번 주 가용 시간: 480분")

    print("기존 작업량: 120분")

    print("신규 작업량: 500분")

    print("전체 작업량: 620분")

    print("실제 가용 시간 초과: 140분")

    result = adjust_checked_draft(
        request,
        initial,
        user_id=USER_ID,
        generate=planner_llm.generate,
    )

    pending = PendingPlannerPlan(
        request=request,
        result=result,
    )

    print(render_planner_result(pending).content)

    print(
        "\n조정 상태:",
        result.adjustment_status,
    )

    print(
        "조정 시도 횟수:",
        result.adjustment_attempts,
    )

    print(
        "문제:",
        result.issue,
    )

    print(
        "실제 저장:",
        result.stored,
    )

    print(
        "\n[구조화된 조정 결과]"
    )

    print(
        json.dumps(
            pending.to_payload(),
            ensure_ascii=False,
            indent=2,
        )
    )


# ==================================================
# 6. 디버그 로그 설정
# ==================================================

def enable_debug():

    logger_names = [
        "app.agents.goal_router",
        "app.agents.goal_setting",
        "app.agents.planner",
        "app.agents.planner_adjustment",
    ]

    for name in logger_names:

        logger = logging.getLogger(name)

        logger.setLevel(logging.DEBUG)

        handler = logging.StreamHandler()

        handler.setFormatter(
            logging.Formatter(
                "[DEBUG] %(message)s"
            )
        )

        logger.addHandler(handler)

        logger.propagate = False


# ==================================================
# 7. 현재 테스트 환경 출력
# ==================================================

def print_profile(profile):

    planning_input = make_planning_input(profile)

    print(f"\n현재 프로필: {profile}")

    for item in planning_input.weekly_context:

        print(
            f"- {item.week_start} | "
            f"가용={item.available_minutes}분 | "
            f"확인={item.availability_confirmed} | "
            f"기존 작업={item.remaining_minutes}분"
        )


def print_help():

    print("""
명령어

/help          명령어 확인
/reset         대화 상태 초기화
/state         전체 대화 상태 JSON 출력
/plan          현재 로드맵 초안 JSON 출력

/seed project       프로젝트 목표 입력
/seed certificate   자격·시험 목표 입력
/seed study         전공 공부 목표 입력
/seed multi         복수 목표 입력

/profile normal     일반 가용 시간
/profile tight      시간 부족
/profile unknown    미입력·미확정 시간
/profile overload   기존 작업 과부하
/profile zero       이번 주 가용 시간 0분

/adjust        실제 LLM 강제 조정 테스트
/quit          종료
""")


# ==================================================
# 8. 실제 대화 테스트 실행
# ==================================================

def main():

    parser = argparse.ArgumentParser(
        description=__doc__
    )

    parser.add_argument(
        "--real",
        action="store_true",
        help="실제 BAZE API 호출에 동의",
    )

    parser.add_argument(
        "--max-calls",
        type=int,
        default=24,
    )

    parser.add_argument(
        "--profile",
        choices=list(PROFILES),
        default="normal",
    )

    parser.add_argument(
        "--debug",
        action="store_true",
    )

    args = parser.parse_args()

    if not args.real:

        parser.error(
            "실제 API를 사용하려면 "
            "--real 옵션을 지정하세요."
        )

    if args.max_calls < 1:

        parser.error(
            "--max-calls는 1 이상이어야 합니다."
        )

    if args.debug:

        enable_debug()

    # Coach, Router, Planner, 일반 Agent가
    # 하나의 호출 횟수 한도를 공유한다.
    budget = CountedLLM(args.max_calls)

    planner_llm = CountedPlannerLLM(budget)

    agent = AgentOrchestrator(
        llm=CountedAgentLLM(budget),

        registry=create_mock_registry(),

        goal_service=GoalSettingService(budget),

        goal_router=GoalRouter(budget),

        planner_service=PlannerService(planner_llm),
    )

    context = GoalConversationContext()

    profile = args.profile

    print("=" * 55)

    print("AIMO B2-04 실제 BAZE 테스트")

    print("AI 모델: 실제 API")

    print("시간 검증 및 서비스 도구: Mock")

    print("실제 DB 저장: 없음")

    print(f"테스트 기준 날짜: {REFERENCE_DATE}")

    print(
        f"학기 기간: "
        f"{SEMESTER_START} ~ {SEMESTER_END}"
    )

    print(f"API 호출 한도: {budget.limit}회")

    print("=" * 55)

    print("가상의 사용자 정보만 입력하세요.")

    print_profile(profile)

    print_help()

    while budget.calls < budget.limit:

        try:

            message = input(
                "\n사용자 > "
            ).strip()

        except (EOFError, KeyboardInterrupt):

            break

        if not message:
            continue

        if message == "/quit":
            break

        if message == "/help":

            print_help()

            continue

        if message == "/reset":

            context = GoalConversationContext()

            print(
                "대화 초기화 완료. "
                "API 호출 횟수와 프로필은 유지합니다."
            )

            continue

        if message == "/state":

            print(
                json.dumps(
                    context.model_dump(mode="json"),
                    ensure_ascii=False,
                    indent=2,
                )
            )

            continue

        if message == "/plan":

            if context.pending_plan is None:

                print("현재 계획 초안이 없습니다.")

            else:

                print(
                    json.dumps(
                        context.pending_plan.to_payload(),
                        ensure_ascii=False,
                        indent=2,
                    )
                )

            continue

        if message.startswith("/seed "):

            scenario = message.split(
                maxsplit=1
            )[1]

            if scenario not in {
                "project",
                "certificate",
                "study",
                "multi",
            }:

                print("지원하지 않는 목표 시나리오입니다.")

                continue

            context = make_seed_context(scenario)

            print("테스트 목표 후보 입력 완료")

            for candidate in context.state.candidates:

                print(
                    f"- {candidate.title} | "
                    f"우선순위={candidate.priority}"
                )

            continue

        if message.startswith("/profile "):

            new_profile = message.split(
                maxsplit=1
            )[1]

            if new_profile not in PROFILES:

                print("지원하지 않는 프로필입니다.")

                continue

            profile = new_profile

            # 이전 계획은 유지하여 가용 시간 변경 시
            # 이전 검증 결과 무효화 여부를 테스트할 수 있다.
            print_profile(profile)

            continue

        if message == "/adjust":

            before = budget.calls

            run_forced_adjustment(planner_llm)

            print(
                f"API 호출 시도: "
                f"{budget.calls - before}회 / "
                f"누적 {budget.calls}/{budget.limit}회"
            )

            continue

        if message.startswith("/"):

            print("알 수 없는 명령어입니다.")

            continue

        before = budget.calls

        response, context = agent.run_turn(
            message,

            user_id=USER_ID,

            context=context,

            reference_date=REFERENCE_DATE,

            planning_input=make_planning_input(
                profile
            ),
        )

        if isinstance(response, ErrorResponse):

            print(
                f"오류 [{response.code}]: "
                f"{response.message}"
            )

        else:

            print(
                f"\nAIMO > {response.content}"
            )

        print(
            f"\nAPI 호출 시도: "
            f"이번 턴 {budget.calls - before}회 / "
            f"누적 {budget.calls}/{budget.limit}회"
        )

        print(
            f"목표 후보: "
            f"{len(context.state.candidates)}개"
        )

        print(
            f"목표 초안 표시: "
            f"{context.draft_presented}"
        )

        for candidate in context.state.candidates:

            print(
                f"- {candidate.candidate_id}: "
                f"{candidate.title} | "
                f"기한={candidate.deadline} | "
                f"필수 누락="
                f"{candidate.required_missing_fields()}"
            )

        if context.pending_plan is not None:

            result = context.pending_plan.result

            print(
                "계획 조정 상태:",
                result.adjustment_status,
            )

            print(
                "시간 검증 기준 확인 가능:",
                result.ready_for_plan_confirmation,
            )

            print(
                "사용자 확인 필요 항목:",
                result.confirmation_requirements,
            )

            print(
                "실제 저장:",
                result.stored,
            )

    print(
        f"\n테스트 종료: "
        f"총 API 호출 시도 {budget.calls}회"
    )


if __name__ == "__main__":

    main()
