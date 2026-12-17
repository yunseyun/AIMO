
"""Chat API 통합 테스트."""

from datetime import date
from unittest.mock import Mock

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.config import Settings, get_settings
from app.main import app

from app.agents import chat_runtime
from app.agents.schemas import (
    MessageResponse,
    ToolCall,
    ToolCallResponse,
)

from app.models import Message
from app.repositories import conversation_repository
from app.services import goal_service

from tests.conftest import (
    USER_A,
    USER_B,
    TEST_SUPABASE_URL,
    TEST_JWT_SECRET,
    auth,
)

import time
import jwt

from app.routers import chat as chat_router

pytestmark = pytest.mark.anyio

TEST_DATE = date(2026, 12, 15)
WEEK_START = "2026-12-14"
MESSAGE = "이번 주 할 일 알려줘"


# ==================================================
# 테스트 실행 환경
# ==================================================

@pytest.fixture
def chat_api(api, monkeypatch):

    settings = Settings(
        _env_file=None,
        supabase_url=TEST_SUPABASE_URL,
        supabase_jwt_secret=TEST_JWT_SECRET,
        ai_mode="mock",
    )

    app.dependency_overrides[get_settings] = (
        lambda: settings
    )

    monkeypatch.setattr(
        chat_runtime,
        "today_kst",
        lambda: TEST_DATE,
    )

    monkeypatch.setattr(
        goal_service,
        "today_kst",
        lambda: TEST_DATE,
    )

    return api


async def create_task(
    api,
    user_id,
    title,
):

    response = await api.post(
        "/semesters",
        headers=auth(user_id),
        json={
            "name": "2026-2",
            "start_date": "2026-09-01",
            "end_date": "2026-12-31",
        },
    )

    assert response.status_code == 201

    response = await api.post(
        "/goals",
        headers=auth(user_id),
        json={
            "title": "테스트 목표",
            "tasks": [
                {
                    "title": title,
                    "est_minutes": 60,
                    "done_criteria": "작업 완료",
                    "week_start": WEEK_START,
                }
            ],
        },
    )

    assert response.status_code == 201


# ==================================================
# 1. 기본 채팅 및 응답 형식
# ==================================================

async def test_chat_message(chat_api):

    response = await chat_api.post(
        "/chat",
        headers=auth(USER_A),
        json={
            "conversation_id": None,
            "message": "안녕",
        },
    )

    assert response.status_code == 200

    body = response.json()

    assert body["conversation_id"] > 0
    assert body["message_id"] > 0
    assert "[Mock AI]" in body["content"]
    assert body["ui_blocks"] == []


# ==================================================
# 2. 실제 DB 작업 조회
# ==================================================

async def test_chat_reads_real_tasks(chat_api):

    await create_task(
        chat_api,
        USER_A,
        "논문 읽기",
    )

    await create_task(
        chat_api,
        USER_B,
        "다른 사용자 작업",
    )

    response = await chat_api.post(
        "/chat",
        headers=auth(USER_A),
        json={
            "message": MESSAGE,
        },
    )

    assert response.status_code == 200

    content = response.json()["content"]

    assert "논문 읽기" in content
    assert "전체 예상 시간: 60분" in content
    assert "다른 사용자 작업" not in content


# ==================================================
# 3. 대화 기록 저장 및 기존 대화 사용
# ==================================================

async def test_chat_conversation_history(chat_api):

    first = await chat_api.post(
        "/chat",
        headers=auth(USER_A),
        json={"message": "안녕"},
    )

    assert first.status_code == 200

    conversation_id = (
        first.json()["conversation_id"]
    )

    second = await chat_api.post(
        "/chat",
        headers=auth(USER_A),
        json={
            "conversation_id": conversation_id,
            "message": MESSAGE,
        },
    )

    assert second.status_code == 200

    assert (
        second.json()["conversation_id"]
        == conversation_id
    )

    history = await chat_api.get(
        f"/conversations/{conversation_id}/messages",
        headers=auth(USER_A),
    )

    assert history.status_code == 200

    messages = history.json()

    assert len(messages) == 4

    assert [m["role"] for m in messages] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]

    assert (
        messages[-1]["id"]
        == second.json()["message_id"]
    )

    assert (
        messages[-1]["content"]
        == second.json()["content"]
    )


# ==================================================
# 4. 다른 사용자의 대화 접근 차단
# ==================================================

async def test_chat_other_user_conversation(chat_api):

    first = await chat_api.post(
        "/chat",
        headers=auth(USER_A),
        json={"message": "안녕"},
    )

    assert first.status_code == 200

    conversation_id = (
        first.json()["conversation_id"]
    )

    response = await chat_api.post(
        "/chat",
        headers=auth(USER_B),
        json={
            "conversation_id": conversation_id,
            "message": "대화 이어서 해줘",
        },
    )

    assert response.status_code == 404


# ==================================================
# 5. 인증 없는 요청 차단
# ==================================================

async def test_chat_requires_auth(chat_api):

    response = await chat_api.post(
        "/chat",
        json={"message": "안녕"},
    )

    assert response.status_code == 401


# ==================================================
# 6. 잘못된 입력 차단
# ==================================================

@pytest.mark.parametrize(
    "payload",
    [
        {"message": "   "},
        {
            "message": "안녕",
            "conversation_id": -1,
        },
        {
            "message": "안녕",
            "user_id": USER_B,
        },
    ],
)
async def test_chat_invalid_request(
    chat_api,
    payload,
):

    response = await chat_api.post(
        "/chat",
        headers=auth(USER_A),
        json=payload,
    )

    assert response.status_code == 422
    assert "detail" in response.json()


# ==================================================
# 7. Real 모드의 실제 Tool 실행 경로
# ==================================================

async def test_chat_real_mode(
    chat_api,
    monkeypatch,
):

    await create_task(
        chat_api,
        USER_A,
        "프로젝트 개발",
    )

    settings = (
        app.dependency_overrides[get_settings]()
    )

    settings.ai_mode = "real"

    llm = Mock(spec=["select", "summarize"])

    llm.select.return_value = ToolCallResponse(
        tool_calls=[
            ToolCall(
                call_id="call_001",
                name="get_weekly_tasks",
                arguments={
                    "week_start": WEEK_START,
                },
            )
        ]
    )

    llm.summarize.return_value = MessageResponse(
        content="작업을 조회했어요.",
    )

    monkeypatch.setattr(
        chat_runtime,
        "BazeAgentLLM",
        lambda **kwargs: llm,
    )

    response = await chat_api.post(
        "/chat",
        headers=auth(USER_A),
        json={"message": MESSAGE},
    )

    assert response.status_code == 200

    assert (
        response.json()["content"]
        == "작업을 조회했어요."
    )

    results = llm.summarize.call_args.args[1]

    assert results[0].status == "success"
    assert results[0].data["mock"] is False

    assert (
        results[0].data["tasks"][0]["title"]
        == "프로젝트 개발"
    )


# ==================================================
# 8. AI 실행 오류 처리
# ==================================================

async def test_chat_llm_failure(
    chat_api,
    monkeypatch,
):

    settings = (
        app.dependency_overrides[get_settings]()
    )

    settings.ai_mode = "real"

    llm = Mock(spec=["select", "summarize"])

    llm.select.side_effect = RuntimeError(
        "internal error"
    )

    monkeypatch.setattr(
        chat_runtime,
        "BazeAgentLLM",
        lambda **kwargs: llm,
    )

    response = await chat_api.post(
        "/chat",
        headers=auth(USER_A),
        json={"message": "안녕"},
    )

    assert response.status_code == 502
    assert "internal error" not in response.text

    conversations = await chat_api.get(
        "/conversations",
        headers=auth(USER_A),
    )

    assert conversations.status_code == 200
    assert conversations.json() == []


# ==================================================
# 최근 대화 기록 조회 및 전달 검증
# ==================================================

async def test_chat_passes_recent_history(
    chat_api,
    monkeypatch,
):

    conversation_id = None

    # 사용자와 AI 메시지 총 12개 생성
    for index in range(6):

        response = await chat_api.post(
            "/chat",
            headers=auth(USER_A),
            json={
                "conversation_id": conversation_id,
                "message": f"이전 메시지 {index}",
            },
        )

        assert response.status_code == 200

        conversation_id = (
            response.json()["conversation_id"]
        )

    # 같은 사용자의 별도 대화 생성
    other = await chat_api.post(
        "/chat",
        headers=auth(USER_A),
        json={
            "message": "별도 대화 메시지",
        },
    )

    assert other.status_code == 200

    # 다른 사용자의 대화 생성
    other_user = await chat_api.post(
        "/chat",
        headers=auth(USER_B),
        json={
            "message": "다른 사용자의 메시지",
        },
    )

    assert other_user.status_code == 200

    # 저장된 대화 기록 확인
    history_response = await chat_api.get(
        f"/conversations/{conversation_id}/messages",
        headers=auth(USER_A),
    )

    assert history_response.status_code == 200

    saved_messages = history_response.json()

    assert len(saved_messages) == 12

    expected_history = [
        {
            "role": msg["role"],
            "content": msg["content"],
        }
        for msg in saved_messages[-10:]
    ]

    # 실제 LLM 대신 Mock 사용
    settings = (
        app.dependency_overrides[get_settings]()
    )

    settings.ai_mode = "real"

    llm = Mock(spec=["select", "summarize"])

    llm.select.return_value = MessageResponse(
        content="이전 대화를 참고했어요.",
    )

    factory = Mock(return_value=llm)

    monkeypatch.setattr(
        chat_runtime,
        "BazeAgentLLM",
        factory,
    )

    response = await chat_api.post(
        "/chat",
        headers=auth(USER_A),
        json={
            "conversation_id": conversation_id,
            "message": "이어서 이야기해 줘.",
        },
    )

    assert response.status_code == 200

    factory.assert_called_once()

    history = factory.call_args.kwargs["history"]

    assert len(history) == 10

    # 현재 대화의 최근 10개만 전달
    assert history == expected_history

    # 현재 메시지는 history에 포함되지 않음
    assert all(
        msg["content"] != "이어서 이야기해 줘."
        for msg in history
    )


# ==================================================
# 새 대화의 맥락 분리 검증
# ==================================================

async def test_new_chat_has_empty_history(
    chat_api,
    monkeypatch,
):

    first = await chat_api.post(
        "/chat",
        headers=auth(USER_A),
        json={
            "message": "이전 대화 메시지",
        },
    )

    assert first.status_code == 200

    settings = (
        app.dependency_overrides[get_settings]()
    )

    settings.ai_mode = "real"

    llm = Mock(spec=["select", "summarize"])

    llm.select.return_value = MessageResponse(
        content="새로운 대화예요.",
    )

    factory = Mock(return_value=llm)

    monkeypatch.setattr(
        chat_runtime,
        "BazeAgentLLM",
        factory,
    )

    response = await chat_api.post(
        "/chat",
        headers=auth(USER_A),
        json={
            "conversation_id": None,
            "message": "새로운 대화 시작",
        },
    )

    assert response.status_code == 200

    assert (
        response.json()["conversation_id"]
        != first.json()["conversation_id"]
    )

    factory.assert_called_once()

    assert (
        factory.call_args.kwargs["history"]
        == []
    )

# ==================================================
# 대화 저장 트랜잭션 및 Rollback 검증
# ==================================================

@pytest.mark.parametrize(
    "existing_conversation",
    [False, True],
)
async def test_chat_save_failure_rolls_back(
    chat_api,
    monkeypatch,
    existing_conversation,
):

    conversation_id = None
    original_messages = []

    # 기존 대화가 있는 경우 먼저 정상적으로 저장
    if existing_conversation:

        first = await chat_api.post(
            "/chat",
            headers=auth(USER_A),
            json={
                "message": "기존 대화",
            },
        )

        assert first.status_code == 200

        conversation_id = (
            first.json()["conversation_id"]
        )

        history = await chat_api.get(
            f"/conversations/{conversation_id}/messages",
            headers=auth(USER_A),
        )

        assert history.status_code == 200

        original_messages = history.json()

    # 저장 실패 전 대화 목록 확인
    before = await chat_api.get(
        "/conversations",
        headers=auth(USER_A),
    )

    assert before.status_code == 200

    original_conversations = before.json()

    # 기존 Repository 저장 함수 보관
    original_add = conversation_repository.add

    async def failing_add(db, obj):

        # 실제 DB에 flush
        await original_add(db, obj)

        # AI 응답 저장 과정에서 강제로 오류 발생
        if (
            isinstance(obj, Message)
            and obj.role == "assistant"
        ):

            raise SQLAlchemyError(
                "forced database error"
            )

    monkeypatch.setattr(
        conversation_repository,
        "add",
        failing_add,
    )

    # 저장 오류가 발생하는 채팅 요청
    response = await chat_api.post(
        "/chat",
        headers=auth(USER_A),
        json={
            "conversation_id": conversation_id,
            "message": "저장 실패 테스트",
        },
    )

    assert response.status_code == 500

    assert response.json() == {
        "detail": "대화 저장 중 오류가 발생했습니다."
    }

    assert (
        "forced database error"
        not in response.text
    )

    # 대화 목록이 이전 상태와 같은지 검증
    after = await chat_api.get(
        "/conversations",
        headers=auth(USER_A),
    )

    assert after.status_code == 200

    assert (
        after.json()
        == original_conversations
    )

    # 기존 대화의 메시지도 변경되지 않았는지 검증
    if existing_conversation:

        history = await chat_api.get(
            f"/conversations/{conversation_id}/messages",
            headers=auth(USER_A),
        )

        assert history.status_code == 200

        assert (
            history.json()
            == original_messages
        )


# ==================================================
# STEP 8. 잘못된 인증 토큰 차단
# ==================================================

@pytest.mark.parametrize(
    "token_case",
    [
        "missing",
        "malformed",
        "expired",
        "invalid_signature",
    ],
)
async def test_chat_rejects_invalid_auth(
    chat_api,
    monkeypatch,
    token_case,
):

    # AI Agent 실행 여부 확인
    factory = Mock()

    monkeypatch.setattr(
        chat_router,
        "build_chat_agent",
        factory,
    )

    now = int(time.time())

    claims = {
        "sub": USER_A,
        "aud": "authenticated",
        "iss": f"{TEST_SUPABASE_URL}/auth/v1",
        "iat": now,
        "exp": now + 3600,
    }

    if token_case == "missing":

        headers = {}

    elif token_case == "malformed":

        headers = {
            "Authorization": "Bearer invalid-token"
        }

    else:

        secret = TEST_JWT_SECRET

        if token_case == "expired":
            claims["exp"] = now - 10

        elif token_case == "invalid_signature":
            secret = (
                "wrong-secret-that-is-long-enough-12345"
            )

        token = jwt.encode(
            claims,
            secret,
            algorithm="HS256",
        )

        headers = {
            "Authorization": f"Bearer {token}"
        }

    response = await chat_api.post(
        "/chat",
        headers=headers,
        json={
            "message": "이번 주 할 일 알려줘",
        },
    )

    # 인증 실패 확인
    assert response.status_code == 401

    assert (
        response.headers["www-authenticate"]
        == "Bearer"
    )

    # AI Agent가 생성되지 않았는지 확인
    factory.assert_not_called()

    # 실패한 요청으로 대화가 생성되지 않았는지 확인
    conversations = await chat_api.get(
        "/conversations",
        headers=auth(USER_A),
    )

    assert conversations.status_code == 200
    assert conversations.json() == []


# ==================================================
# STEP 8. 대화 소유권 및 AI 실행 차단
# ==================================================

@pytest.mark.parametrize(
    "conversation_case",
    [
        "other_user",
        "not_found",
    ],
)
async def test_chat_blocks_unauthorized_conversation(
    chat_api,
    monkeypatch,
    conversation_case,
):

    # 사용자 A의 대화 생성
    first = await chat_api.post(
        "/chat",
        headers=auth(USER_A),
        json={
            "message": "사용자 A의 대화",
        },
    )

    assert first.status_code == 200

    conversation_id = (
        first.json()["conversation_id"]
    )

    # 사용자 A의 기존 대화 기록 확인
    before = await chat_api.get(
        f"/conversations/{conversation_id}/messages",
        headers=auth(USER_A),
    )

    assert before.status_code == 200

    original_messages = before.json()

    # AI Agent 실행 여부 확인
    factory = Mock()

    monkeypatch.setattr(
        chat_router,
        "build_chat_agent",
        factory,
    )

    if conversation_case == "other_user":

        target_id = conversation_id

    else:

        # 테스트 DB에 존재하지 않는 대화 ID
        target_id = conversation_id + 1

    # 사용자 B가 접근 시도
    response = await chat_api.post(
        "/chat",
        headers=auth(USER_B),
        json={
            "conversation_id": target_id,
            "message": "이전 대화 내용을 알려줘",
        },
    )

    assert response.status_code == 404

    assert response.json() == {
        "detail": "대화를 찾을 수 없습니다."
    }

    # 접근 권한 확인 전에 AI가 실행되지 않아야 함
    factory.assert_not_called()

    # 사용자 A의 기존 대화가 변경되지 않았는지 확인
    after = await chat_api.get(
        f"/conversations/{conversation_id}/messages",
        headers=auth(USER_A),
    )

    assert after.status_code == 200
    assert after.json() == original_messages

    # 사용자 B에게 새로운 대화가 생성되지 않아야 함
    conversations = await chat_api.get(
        "/conversations",
        headers=auth(USER_B),
    )

    assert conversations.status_code == 200
    assert conversations.json() == []


async def test_chat_preserves_server_ui_blocks(chat_api, monkeypatch):
    """서버가 만든 테스트 카드가 응답과 메시지 이력에 동일하게 남는다."""
    from app.schemas.conversation import UiBlock

    # 전달 경로 테스트용 가짜 카드: 실제 학기 생성/확정은 하지 않는다.
    block = UiBlock(type="semester_card", ref={
        "draft_id": "s-test", "status": "pending", "mode": "create",
        "semester_id": None, "name": "테스트 학기",
        "start_date": "2026-12-21", "end_date": "2027-02-28",
    })
    agent = Mock(spec=["run"])
    agent.run.return_value = MessageResponse(content="학기 정보를 확인해 주세요.", ui_blocks=[block])
    monkeypatch.setattr(chat_router, "build_chat_agent", lambda **kwargs: agent)

    response = await chat_api.post("/chat", headers=auth(USER_A), json={"message": "학기 설정"})
    assert response.status_code == 200, response.text
    body = response.json()
    expected = [block.model_dump(mode="json")]
    assert body["ui_blocks"] == expected

    history = await chat_api.get(f"/conversations/{body['conversation_id']}/messages", headers=auth(USER_A))
    assert history.status_code == 200, history.text
    assert history.json()[0]["ui_blocks"] == []
    assert history.json()[-1]["id"] == body["message_id"]
    assert history.json()[-1]["ui_blocks"] == expected
