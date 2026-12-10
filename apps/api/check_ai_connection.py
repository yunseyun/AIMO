
from app.agents.llm_client import LLMError
from app.agents.llm_provider import generate_response

def main():
    message = (
        "안녕! 너는 AIMO라는 대학생 목표 관리 AI야. "
        "짧게 자기소개해 줘."
    )

    print("사용자:", message)
    print("AI 응답 요청 중...")

    try:
        answer = generate_response(message)
        print("AI:", answer)

    except LLMError as error:
        print("오류:", error)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
