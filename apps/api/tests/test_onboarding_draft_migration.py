"""Legacy card history is backfilled without reopening terminal drafts."""
from datetime import date
from alembic import command
from sqlalchemy import MetaData, Table, create_engine, select
from app.config import get_settings
from tests.test_migrations import _config


def test_backfill_legacy_draft_cards(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'legacy.db'}"
    monkeypatch.setenv('DATABASE_URL', url)
    get_settings.cache_clear()
    engine = create_engine(url)
    try:
        cfg = _config(url)
        command.upgrade(cfg, 'b9f41d207ce3')
        with engine.begin() as conn:
            md = MetaData()
            users = Table('users', md, autoload_with=conn)
            convs = Table('conversations', md, autoload_with=conn)
            semesters = Table('semesters', md, autoload_with=conn)
            msgs = Table('messages', md, autoload_with=conn)
            conn.execute(users.insert().values(id='legacy-user'))
            conn.execute(semesters.insert().values(id=77, user_id='legacy-user', name='기존 학기',
                start_date=date(2026,9,1), end_date=date(2026,12,20)))
            raw = {'draft_id':'pending', 'name':'학기', 'start_date':'2027-03-01', 'end_date':'2027-06-30'}
            conn.execute(convs.insert().values(id=1, user_id='legacy-user', agent_state={
                'schema_version':1, 'semester_collection':raw, 'semester_confirmations':{'saved':2}}, state_version=4))
            for mid, did, status in [(1,'saved','pending'),(2,'saved','saved'),(3,'old','pending'),
                                     (4,'rejected','pending'),(5,'rejected','rejected'),(6,'pending','pending')]:
                ref = {**raw, 'draft_id':did, 'status':status, 'semester_id':77 if status=='saved' else None}
                conn.execute(msgs.insert().values(id=mid, conversation_id=1, role='assistant', content='card',
                    ui_blocks=[{'type':'semester_card','ref':ref}]))
        command.upgrade(cfg, 'head')
        with engine.connect() as conn:
            ledger = Table('onboarding_drafts', MetaData(), autoload_with=conn)
            rows = {r['draft_id']:r for r in conn.execute(select(ledger)).mappings()}
            assert {k:r['status'] for k,r in rows.items()} == {'pending':'pending','saved':'saved','old':'superseded','rejected':'rejected'}
            assert rows['pending']['payload'] == raw
            assert rows['saved']['result'] == {'semester_id':77} and rows['saved']['decision_message_id'] == 2
            assert rows['rejected']['decision_message_id'] == 5
            assert conn.execute(select(convs.c.agent_state)).scalar_one()['semester_collection'] == raw
        command.downgrade(cfg, 'b9f41d207ce3')
        with engine.connect() as conn:
            assert len(conn.execute(select(msgs)).all()) == 6
            assert conn.execute(select(semesters.c.name)).scalar_one() == '기존 학기'
    finally:
        engine.dispose()
        get_settings.cache_clear()
