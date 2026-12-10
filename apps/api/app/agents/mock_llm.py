
from app.agents.llm_client import LLMError


def call_mock_llm(message: str) -> str:
    """실제 AI API를 호출하지 않고 테스트용 응답을 반환한다."""

    if not message or not message.strip():
        raise LLMError("사용자 메시지가 비어 있습니다.")

    return (
        "[Mock AI] 안녕! 나는 AIMO야. "
        "너의 학기 목표를 계획하고 달성할 수 있도록 도와줄게."
    )
