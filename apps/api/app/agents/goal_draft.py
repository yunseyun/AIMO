"""승인 전 목표 초안 생성 및 채팅 본문 구성. 저장은 수행하지 않는다."""

from .goal_schemas import GoalDraftResponse, GoalSettingState
from .schemas import MessageResponse


class GoalDraftNotReady(ValueError):
    """초안을 만들기 위한 최소 정보가 부족하다."""


def build_goal_draft(state: GoalSettingState) -> GoalDraftResponse:
    """수집된 후보로부터 결정적으로 승인 대기 초안을 생성한다."""
    state = GoalSettingState.model_validate(state.model_dump())
    if not state.candidates:
        raise GoalDraftNotReady("목표 후보가 없습니다.")
    if any(candidate.required_missing_fields() for candidate in state.candidates):
        raise GoalDraftNotReady("목표 제목, 완료 기준, 기한 확인이 필요합니다.")
    return GoalDraftResponse.from_state(state, content="목표 초안을 확인해 주세요.")


def render_goal_draft(response: GoalDraftResponse) -> MessageResponse:
    """검증된 초안만 이용해 기존 채팅 본문에 표시할 텍스트를 생성한다.

    모델의 자유 형식 content는 사용하지 않는다. 이 함수는 승인이나 저장을
    수행하지 않으며 DB 식별자 및 UI 블록도 생성하지 않는다.
    """
    response = GoalDraftResponse.model_validate(response.model_dump())
    lines = ["아직 저장하지 않은 목표 초안이에요."]
    for index, draft in enumerate(response.drafts, start=1):
        lines.extend(["", f"{index}. {draft.title}"])
        if draft.description is not None:
            lines.append(f"   설명: {draft.description}")
        lines.append(f"   완료 기준: {draft.completion_criteria}")
        deadline = draft.deadline.isoformat() if draft.deadline is not None else "미정"
        lines.append(f"   기한: {deadline}")
        if draft.priority is not None:
            lines.append(f"   우선순위(참고): {draft.priority}")
        if draft.current_level is not None:
            lines.append(f"   현재 수준(참고): {draft.current_level}")
        if draft.weekly_available_minutes is not None:
            lines.append(f"   주간 가용 시간(참고, 배정 아님): {draft.weekly_available_minutes}분")
    lines.extend(["", "목표 내용을 확인해 주세요. 수정할 부분이 있으면 목표 번호와 변경 내용을 알려 주세요. 확인 후 다음 계획 단계로 진행할 수 있어요."])
    return MessageResponse(content="\n".join(lines))
