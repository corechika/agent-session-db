from pathlib import Path

from codex_session.exporter import render_review_markdown
from codex_session.indexer import index_source
from codex_session.storage import connect, initialize_schema, search_sessions

FIXTURE_DIR = Path(__file__).parent / "fixtures"


def test_index_search_and_export_round_trip(tmp_path: Path) -> None:
    db_path = tmp_path / "sessions.sqlite3"
    conn = connect(db_path)
    initialize_schema(conn)

    result = index_source(conn, FIXTURE_DIR, incremental=False)
    matches = search_sessions(conn, "pytest", limit=10)
    markdown = render_review_markdown(conn, "session-1")

    assert result.files_indexed == 2
    assert result.sessions_indexed == 2
    assert matches[0]["session_id"] == "session-1"
    assert "Please fix tests with token [REDACTED]" in markdown
    assert "FAILED tests/test_example.py" in markdown
    assert "sk-test-secret" not in markdown


def test_incremental_index_skips_unchanged_files(tmp_path: Path) -> None:
    db_path = tmp_path / "sessions.sqlite3"
    conn = connect(db_path)
    initialize_schema(conn)

    first = index_source(conn, FIXTURE_DIR, incremental=True)
    second = index_source(conn, FIXTURE_DIR, incremental=True)

    assert first.files_indexed == 2
    assert second.files_indexed == 0
