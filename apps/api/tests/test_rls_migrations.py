"""Supabase는 public 테이블을 anon 키로 REST에 노출한다. 모든 테이블이 어떤 마이그레이션에서든 RLS를 켜야 한다."""

from pathlib import Path

import app.models  # noqa: F401  모델 등록
from app.db.base import Base

VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"


def test_every_table_enables_rls_in_a_migration():
    rls_sources = [
        p.read_text(encoding="utf-8")
        for p in VERSIONS.glob("*.py")
        if "ENABLE ROW LEVEL SECURITY" in p.read_text(encoding="utf-8")
    ]
    missing = [t for t in Base.metadata.tables if not any(f'"{t}"' in src for src in rls_sources)]
    assert not missing, f"RLS를 켜지 않은 테이블: {missing}. 테이블을 만드는 마이그레이션에서 ENABLE ROW LEVEL SECURITY를 실행하세요"
