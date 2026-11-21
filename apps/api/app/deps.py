DEMO_USER_ID = 1


def get_current_user_id() -> int:
    """데모용 고정 유저.

    TODO: 정식 인증 시 Supabase JWT를 검증해 user_id를 반환하도록 교체.
    모든 서비스 함수가 user_id를 인자로 받으므로 이 함수만 바꾸면 된다.
    """
    return DEMO_USER_ID
