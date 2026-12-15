"""Smoke runner guard tests; no app startup, DB connection, or model calls."""

import pytest

from scripts.check_integrated_chat import CallBudget, CheckFailed, card, isolated_env


def test_mock_overrides_db_auth_and_credentials(tmp_path):
    env = isolated_env(tmp_path / 'test.db', 'mock', 'fake-test-secret')
    assert env['DATABASE_URL'] == 'sqlite:///' + (tmp_path / 'test.db').resolve().as_posix()
    assert env['ENABLE_INTEGRATED_CHAT'] == 'true'
    assert env['ENABLE_DEV_ROUTES'] == 'false'
    assert env['SUPABASE_URL'] == 'https://smoke.invalid'
    assert env['SUPABASE_JWT_SECRET'] == 'fake-test-secret'
    assert all(env[k] == '' for k in ('OPENAI_API_KEY', 'OPENAI_BASE_URL', 'OPENAI_MODEL'))


def test_real_keeps_provider_configuration_but_not_db(tmp_path):
    env = isolated_env(tmp_path / 'test.db', 'real', 'fake-test-secret')
    assert env['AI_MODE'] == 'real'
    assert env['DATABASE_URL'].startswith('sqlite:///')
    assert not any(k.startswith('OPENAI_') for k in env)


def test_budget_never_calls_factory_in_mock():
    def forbidden():
        pytest.fail('Mock must not construct an external client')
    budget = CallBudget(0, forbidden, RuntimeError)
    with pytest.raises(RuntimeError):
        budget()
    assert budget.used == 0 and budget.denied == 1


def test_budget_limits_attempts_in_real():
    calls = []
    budget = CallBudget(2, lambda: calls.append('called'), RuntimeError)
    budget()
    budget()
    with pytest.raises(RuntimeError):
        budget()
    assert len(calls) == budget.used == 2 and budget.denied == 1


def test_missing_card_is_failure():
    assert card({'ui_blocks': [{'type': 'goal_card', 'ref': {'draft_id': 'd-test'}}]}, 'goal_card') == {'draft_id': 'd-test'}
    with pytest.raises(CheckFailed):
        card({'ui_blocks': []}, 'goal_card')
