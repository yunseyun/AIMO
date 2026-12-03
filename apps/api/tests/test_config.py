import pytest

from app.config import Settings


@pytest.mark.parametrize(
    ("url", "async_url", "sync_url"),
    [
        ("sqlite:///./aimo.db", "sqlite+aiosqlite:///./aimo.db", "sqlite:///./aimo.db"),
        ("postgresql://u:p@h:5432/db", "postgresql+psycopg://u:p@h:5432/db", "postgresql+psycopg://u:p@h:5432/db"),
        ("postgres://u:p@h:6543/db", "postgresql+psycopg://u:p@h:6543/db", "postgresql+psycopg://u:p@h:6543/db"),
        ("postgresql+psycopg2://u:p@h/db", "postgresql+psycopg://u:p@h/db", "postgresql+psycopg://u:p@h/db"),
    ],
)
def test_database_url_drivers(url, async_url, sync_url):
    s = Settings(database_url=url)
    assert s.async_database_url == async_url
    assert s.sync_database_url == sync_url


def test_cors_origins_parsed_from_comma_list():
    s = Settings(cors_origins="https://a.vercel.app, https://b.vercel.app,")
    assert s.cors_origin_list == ["https://a.vercel.app", "https://b.vercel.app"]
