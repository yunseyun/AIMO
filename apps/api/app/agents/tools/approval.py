
"""AIMO Agent 도구 실행 승인 정책."""

from dataclasses import dataclass
from enum import Enum

from app.agents.tools.definitions import (
    ToolDefinition,
    ToolType,
)


# ==================================================
# 1. 승인 판단 결과
# ==================================================

class ApprovalStatus(str, Enum):

    ALLOWED = "allowed"

    BLOCKED = "blocked"

    APPROVAL_REQUIRED = "approval_required"


# ==================================================
# 2. 승인 판단 결과 객체
# ==================================================

@dataclass(frozen=True)
class ApprovalDecision:

    status: ApprovalStatus

    message: str

    @property
    def allowed(self) -> bool:

        return self.status == ApprovalStatus.ALLOWED


# ==================================================
# 3. 승인 게이트
# ==================================================

class ApprovalGate:
    """서버에서 도구의 실행 가능 여부를 판단한다."""

    def evaluate(
        self,
        tool: ToolDefinition,
    ) -> ApprovalDecision:

        # ------------------------------------------
        # 조회 도구
        # ------------------------------------------

        if tool.tool_type == ToolType.READ:

            return ApprovalDecision(
                status=ApprovalStatus.ALLOWED,
                message="조회 도구 실행이 허용됩니다.",
            )

        # ------------------------------------------
        # 별도 승인이 필요한 상태 변경 도구
        # ------------------------------------------

        if (
            tool.tool_type
            == ToolType.APPROVAL_REQUIRED
        ):

            return ApprovalDecision(
                status=(
                    ApprovalStatus.APPROVAL_REQUIRED
                ),
                message=(
                    "사용자 승인 확인이 필요한 작업입니다. "
                    "아직 실행되지 않았습니다."
                ),
            )

        # ------------------------------------------
        # 명시적인 사용자 요청이 필요한 변경 도구
        # ------------------------------------------

        if tool.tool_type == ToolType.WRITE:

            return ApprovalDecision(
                status=ApprovalStatus.BLOCKED,
                message=(
                    "서버에서 사용자의 명시적인 "
                    "변경 요청을 확인해야 합니다. "
                    "아직 실행되지 않았습니다."
                ),
            )

        # ------------------------------------------
        # 정의되지 않은 정책은 기본 차단
        # ------------------------------------------

        return ApprovalDecision(
            status=ApprovalStatus.BLOCKED,
            message="허용되지 않은 도구 실행 정책입니다.",
        )
