import pytest
from app.agents.goal_followup import goal_completion_target, is_semester_review
from app.schemas.chat import ChatRequest
from pydantic import ValidationError


def test_explicit_goal_report():
    assert goal_completion_target('토익 850점 목표 달성했어!') == '토익 850점'
    assert goal_completion_target('목표 #12 완료했어') == '#12'
    assert goal_completion_target('목표 달성했어') == ''


def test_not_a_goal_report():
    for text in ('논문 읽기 완료했어', '토익 목표 달성했어?', '아직 토익 목표 달성했어',
                 '토익 목표 달성하고 싶어', '목표 토익 그리고 논문 완료했어'):
        assert goal_completion_target(text) is None


def test_review_intent():
    assert is_semester_review('학기 정보 수정')
    assert is_semester_review('현재 학기 정보 확인해 줘')
    assert not is_semester_review('학기 정보 수정 말고 목표를 만들래')


def test_revision_schema():
    body = {'message':'수정', 'action':{'type':'revise_semester_draft','draft_id':'s-1', 'changes':{'end_date':'2027-02-28'}}}
    assert ChatRequest.model_validate(body).action.changes.end_date.isoformat() == '2027-02-28'
    for changes in ({'name':None}, {'semester_id':1}):
        body['action']['changes'] = changes
        with pytest.raises(ValidationError):
            ChatRequest.model_validate(body)
