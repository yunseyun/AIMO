from datetime import date
from unittest.mock import Mock

from app.agents.semester_setting import SemesterCollection, collect_semester

TODAY = date(2026, 12, 14)


def turn(message, state=None, llm=None):
    return collect_semester(message, state or SemesterCollection(), reference_date=TODAY, llm=llm)


def test_collect_across_turns_and_render_card():
    response, state = turn("학기 이름: 2026 겨울방학")
    assert not response.ui_blocks and state.name == "2026 겨울방학"
    response, state = turn("시작일 2026-12-21", state)
    assert not response.ui_blocks and state.start_date == date(2026, 12, 21)
    response, state = turn("종료일 2027년 2월 28일", state)
    card = response.ui_blocks[0]
    assert card.type == "semester_card"
    assert card.ref == {"draft_id": state.draft_id, "status": "pending", "mode": "create", "semester_id": None,
                        "name": "2026 겨울방학", "start_date": "2026-12-21", "end_date": "2027-02-28"}


def test_complete_yearless_range_is_inferred_and_reviewed():
    llm = Mock()
    response, state = turn("겨울방학 12월 21일부터 2월 28일까지", llm=llm)
    assert state.name == "겨울방학" and state.start_date == date(2026,12,21) and state.end_date == date(2027,2,28)
    assert response.ui_blocks[0].ref['status']=='pending' and '연도가 맞는지' in response.content
    llm.generate.assert_not_called()


def test_single_yearless_date_and_hallucinated_dates_not_accepted():
    llm = Mock()
    llm.generate.return_value = '{"name":"겨울방학","start_date":"2026-12-21","end_date":"2027-02-28"}'
    response,state=turn('겨울방학 12월 21일부터',llm=llm)
    assert state.start_date is None and state.end_date is None and not response.ui_blocks


def test_invalid_range_and_expired_period_not_card():
    response, state = turn("학기 이름: 겨울방학, 2027-03-01 ~ 2027-02-28")
    assert not response.ui_blocks
    response, state = turn("종료일 2027-03-31", state)
    assert response.ui_blocks
    response, state = turn("학기 이름: 지난 학기, 2026-01-01 ~ 2026-06-30")
    assert not response.ui_blocks and state.draft_id is None


def test_revision_changes_draft_and_plain_approval_is_not_save():
    _, state = turn("학기 이름: 겨울방학, 2026-12-21 ~ 2027-02-28")
    first_id = state.draft_id
    response, state = turn("확정할게", state)
    assert state.draft_id == first_id and response.ui_blocks[0].ref["status"] == "pending"
    response, state = turn("종료일 2027-03-01", state)
    assert state.draft_id != first_id and response.ui_blocks[0].ref["end_date"] == "2027-03-01"


def test_explicit_range_from_deployed_chat_does_not_need_llm():
    for message in (
        "겨울방학 2026-12-28일부터 2027-2-28일까지",
        "겨울방학 2026-12-28부터 2027-2-28",
        "겨울방학, 2026-12-28부터 2027-02-28까지",
        "겨울방학 2026년 12월 28일부터 2027년 2월 28일까지",
        "겨울방학 2026-12-28 ~ 2027-2-28",
    ):
        for llm in (None, Mock()):
            response, state = turn(message, llm=llm)
            assert state.name == "겨울방학"
            assert state.start_date == date(2026, 12, 28)
            assert state.end_date == date(2027, 2, 28)
            card = response.ui_blocks[0]
            assert card.type == "semester_card" and card.ref["status"] == "pending"
            assert card.ref["end_date"] == "2027-02-28"
            if llm is not None:
                llm.generate.assert_not_called()


def test_explicit_range_repairs_existing_partial_collection():
    llm = Mock()
    initial = SemesterCollection(name="겨울방학", start_date=date(2026, 12, 28))
    response, state = turn("겨울방학 2026-12-28부터 2027-2-28", initial, llm=llm)
    assert response.ui_blocks[0].ref["end_date"] == "2027-02-28"
    assert state.draft_id is not None
    # Repeating the same valid range does not replace the same pending card.
    _, repeated = turn("겨울방학 2026-12-28부터 2027-2-28", state, llm=llm)
    assert repeated.draft_id == state.draft_id
    llm.generate.assert_not_called()


def test_dates_before_name_and_single_date_completing_pending_fields():
    llm = Mock()
    response, state = turn("2026-12-28부터 2027-2-28까지", llm=llm)
    assert state.start_date == date(2026, 12, 28)
    assert state.end_date == date(2027, 2, 28)
    assert "학기 이름" in response.content and not response.ui_blocks
    llm.generate.assert_not_called()
    llm.generate.return_value = '{"name":"겨울방학","start_date":null,"end_date":null}'
    response, state = turn("겨울방학", state, llm=llm)
    assert response.ui_blocks[0].ref["name"] == "겨울방학"
    llm.reset_mock()
    initial = SemesterCollection(name="겨울방학", start_date=date(2026, 12, 28))
    response, state = turn("2027-2-28", initial, llm=llm)
    assert response.ui_blocks[0].ref["end_date"] == "2027-02-28"
    llm.generate.assert_not_called()


def test_explicit_pair_still_validates_dates_and_does_not_infer_intent():
    llm = Mock()
    response, state = turn("겨울방학 2027-3-1부터 2027-2-28까지", llm=llm)
    assert not response.ui_blocks and state.draft_id is None
    llm.generate.assert_not_called()
    llm.generate.return_value = '{"name":null,"start_date":null,"end_date":null}'
    response, state = turn("겨울방학 2026-12-28부터 2027-2-28까지로 설정하지 마", llm=llm)
    assert not response.ui_blocks and state.start_date is None
    llm.generate.assert_called_once()
