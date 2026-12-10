
import os
from pathlib import Path

from dotenv import load_dotenv

from app.agents.llm_client import call_llm, LLMError
from app.agents.mock_llm import call_mock_llm


def generate_response(message: str) -> str:
    """설정된 실행 모드에 따라 AI 응답을 생성한다."""

    env_path = Path(__file__).resolve().parents[2] / ".env"
    load_dotenv(env_path)

    mode = os.getenv("AI_MODE", "mock").strip().lower()

    if mode in ("", "mock"):
        return call_mock_llm(message)

    if mode == "real":
        return call_llm(message)

    raise LLMError("AI_MODE는 mock 또는 real이어야 합니다.")
