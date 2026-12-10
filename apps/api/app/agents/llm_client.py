
import os
from pathlib import Path

from dotenv import load_dotenv
from openai import (
    OpenAI,
    AuthenticationError,
    APIConnectionError,
    APITimeoutError,
    RateLimitError,
    BadRequestError,
    APIError,
)


class LLMError(Exception):
    """AI 호출 관련 공통 예외."""


def get_client() -> OpenAI:
    """환경 변수를 이용해 AI API 클라이언트를 생성한다."""

    env_path = Path(__file__).resolve().parents[2] / ".env"
    load_dotenv(env_path)

    api_key = os.getenv("OPENAI_API_KEY")
    base_url = os.getenv("OPENAI_BASE_URL")

    if not api_key or not base_url:
        raise LLMError("AI API 설정이 누락되었습니다.")

    return OpenAI(
        api_key=api_key,
        base_url=base_url,
        timeout=60.0,
        max_retries=0,
    )



def call_llm(message: str) -> str:
    """사용자 메시지를 AI 모델에 전송하고 응답을 반환한다."""

    if not message or not message.strip():
        raise LLMError("사용자 메시지가 비어 있습니다.")

    env_path = Path(__file__).resolve().parents[2] / ".env"
    load_dotenv(env_path)

    model = os.getenv("OPENAI_MODEL", "").strip()

    if not model:
        raise LLMError("AI 모델 설정이 누락되었습니다.")

    client = get_client()

    try:

        response = client.responses.create(
            model=model,
            input=message,
        )

        answer = response.output_text

        if not answer or not answer.strip():
            raise LLMError("AI 응답에 텍스트가 없습니다.")

        return answer

    except AuthenticationError:
        raise LLMError("API 인증에 실패했습니다.") from None

    except APITimeoutError:
        raise LLMError("AI 응답 시간이 초과되었습니다.") from None

    except APIConnectionError:
        raise LLMError("AI 서버에 연결할 수 없습니다.") from None

    except RateLimitError:
        raise LLMError("API 요청 한도를 초과했습니다.") from None

    except BadRequestError:
        raise LLMError("잘못된 API 요청입니다.") from None

    except APIError:
        raise LLMError("AI API 호출 중 문제가 발생했습니다.") from None

    finally:
        client.close()
