"""동기 AI와 비동기 서비스 연결 테스트."""

import asyncio
import threading

import pytest

from app.agents.async_bridge import (
    call_async_service,
    run_sync_agent,
)

# 1. AI가 별도의 스레드에서 실행되는지 검증

@pytest.mark.anyio
async def test_sync_agent_runs_in_worker_thread():

    main_thread = threading.get_ident()

    def agent():
        return threading.get_ident()

    result = await run_sync_agent(agent)

    assert result != main_thread

# 2. 서비스가 기존 Event Loop에서 실행되는지 검증

@pytest.mark.anyio
async def test_async_service_returns_to_original_event_loop():

    original_loop = asyncio.get_running_loop()

    async def service(user_id, *, week_start):

        assert asyncio.get_running_loop() is original_loop

        return {
            "user_id": user_id,
            "week_start": week_start,
        }

    def agent():

        return call_async_service(
            service,
            "test-user",
            week_start="2026-12-14",
        )

    result = await run_sync_agent(agent)

    assert result == {
        "user_id": "test-user",
        "week_start": "2026-12-14",
    }

# 3. 서비스 함수 오류가 전달되는지 검증

@pytest.mark.anyio
async def test_async_service_error_propagates():

    async def service():
        raise ValueError("service error")

    def agent():
        return call_async_service(service)

    with pytest.raises(ValueError, match="service error"):
        await run_sync_agent(agent)

# 4. AI 함수 오류가 전달되는지 검증

@pytest.mark.anyio
async def test_sync_agent_error_propagates():

    def agent():
        raise RuntimeError("agent error")

    with pytest.raises(RuntimeError, match="agent error"):
        await run_sync_agent(agent)