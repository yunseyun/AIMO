from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect

from app.db.base import Base

TABLES = {"users", "semesters", "goals", "milestones", "tasks"}


def _config(url: str) -> Config:
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def test_upgrade_matches_models_and_downgrade_cleans(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'mig.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    from app.config import get_settings

    get_settings.cache_clear()
    try:
        cfg = _config(url)
        command.upgrade(cfg, "head")
        engine = create_engine(url)
        with engine.connect() as conn:
            assert TABLES <= set(inspect(conn).get_table_names())
            diff = compare_metadata(MigrationContext.configure(conn, opts={"render_as_batch": True}), Base.metadata)
            assert diff == [], f"모델과 마이그레이션이 다름: {diff}"

        command.downgrade(cfg, "base")
        with engine.connect() as conn:
            assert not (TABLES & set(inspect(conn).get_table_names()))
        engine.dispose()
    finally:
        get_settings.cache_clear()
