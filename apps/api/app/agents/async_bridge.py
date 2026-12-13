"""동기 AI Agent와 비동기 백엔드 서비스의 연결 모듈."""

from collections.abc import Awaitable, Callable
from functools import partial
from typing import Any, TypeVar

from anyio import from_thread
from fastapi.concurrency import run_in_threadpool

T = TypeVar("T")

async def run_sync_agent(
    agent_fn: Callable[..., T],
    *args: Any,
    **kwargs: Any,
) -> T:
    """동기 AI Agent를 별도의 Worker Thread에서 실행한다."""

    return await run_in_threadpool(
        agent_fn,
        *args,
        **kwargs,
    )

def call_async_service(
    service_fn: Callable[..., Awaitable[T]],
    *args: Any,
    **kwargs: Any,
) -> T:
    """Worker Thread에서 비동기 서비스 함수를 호출한다."""

    return from_thread.run(
        partial(
            service_fn,
            *args,
            **kwargs,
        )
    )