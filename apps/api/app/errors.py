"""서비스 계층 오류. HTTPException을 상속해 라우터에서 그대로 {"detail": ...} 응답이 된다."""

from fastapi import HTTPException, status


class NotFoundError(HTTPException):
    """없거나 다른 사용자의 리소스 (존재 여부를 드러내지 않는다)."""

    def __init__(self, detail: str):
        super().__init__(status_code=status.HTTP_404_NOT_FOUND, detail=detail)


class ConflictError(HTTPException):
    """이미 처리됐거나 현재 상태와 충돌하는 요청."""

    def __init__(self, detail: str):
        super().__init__(status_code=status.HTTP_409_CONFLICT, detail=detail)


class AffectedConflictError(Exception):
    """409에 영향받는 항목을 함께 돌려준다: {"detail": ..., "affected": {...}} (학기 수정 범위 충돌)."""

    def __init__(self, detail: str, affected: dict):
        self.detail, self.affected = detail, affected
