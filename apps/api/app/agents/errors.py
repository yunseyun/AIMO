
"""AIMO Agent 공통 오류 코드 및 메시지."""

from enum import Enum


class AgentErrorCode(str, Enum):

    INVALID_MESSAGE = "INVALID_MESSAGE"

    INVALID_USER_CONTEXT = "INVALID_USER_CONTEXT"

    UNKNOWN_TOOL = "UNKNOWN_TOOL"

    INVALID_ARGUMENTS = "INVALID_ARGUMENTS"

    WRITE_NOT_ALLOWED = "WRITE_NOT_ALLOWED"

    TOOL_NOT_AVAILABLE = "TOOL_NOT_AVAILABLE"

    TOOL_EXECUTION_ERROR = "TOOL_EXECUTION_ERROR"

    INVALID_TOOL_RESULT = "INVALID_TOOL_RESULT"

    TOOL_CALL_LIMIT_EXCEEDED = (
        "TOOL_CALL_LIMIT_EXCEEDED"
    )

    LLM_REQUEST_ERROR = "LLM_REQUEST_ERROR"

    LLM_SUMMARY_ERROR = "LLM_SUMMARY_ERROR"

    INVALID_LLM_RESPONSE = "INVALID_LLM_RESPONSE"

    INVALID_FINAL_RESPONSE = "INVALID_FINAL_RESPONSE"


ERROR_MESSAGES = {

    AgentErrorCode.INVALID_MESSAGE:
        "사용자 메시지가 비어 있습니다.",

    AgentErrorCode.INVALID_USER_CONTEXT:
        "유효한 사용자 정보가 없습니다.",

    AgentErrorCode.UNKNOWN_TOOL:
        "등록되지 않은 도구입니다.",

    AgentErrorCode.INVALID_ARGUMENTS:
        "도구 실행에 필요한 인자가 올바르지 않습니다.",

    AgentErrorCode.WRITE_NOT_ALLOWED:
        "현재 실행 경로에서는 상태 변경이 허용되지 않습니다.",

    AgentErrorCode.TOOL_NOT_AVAILABLE:
        "현재 사용할 수 없는 도구가 요청되었습니다.",

    AgentErrorCode.TOOL_EXECUTION_ERROR:
        "도구 실행 중 오류가 발생했습니다.",

    AgentErrorCode.INVALID_TOOL_RESULT:
        "도구 실행 결과의 형식이 올바르지 않습니다.",

    AgentErrorCode.TOOL_CALL_LIMIT_EXCEEDED:
        "한 번에 처리할 수 있는 도구 요청 수를 초과했습니다.",

    AgentErrorCode.LLM_REQUEST_ERROR:
        "AI 응답을 생성하지 못했습니다. "
        "잠시 후 다시 시도해 주세요.",

    AgentErrorCode.LLM_SUMMARY_ERROR:
        "도구 조회 결과를 답변으로 생성하지 못했습니다.",

    AgentErrorCode.INVALID_LLM_RESPONSE:
        "AI 응답 형식이 올바르지 않습니다.",

    AgentErrorCode.INVALID_FINAL_RESPONSE:
        "최종 AI 응답 형식이 올바르지 않습니다.",

}


def get_error_message(
    code: AgentErrorCode,
) -> str:
    """사용자에게 전달할 공통 오류 메시지를 반환한다."""

    return ERROR_MESSAGES[code]
