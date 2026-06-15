import json
import shutil
from pathlib import Path

from codex_session.exporter import render_review_markdown
from codex_session.indexer import index_source
from codex_session.storage import connect, get_session_bundle, initialize_schema, search_sessions

FIXTURE_DIR = Path(__file__).parent / "fixtures"


def test_index_search_and_export_round_trip(tmp_path: Path) -> None:
    db_path = tmp_path / "sessions.duckdb"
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


def test_search_matches_all_query_terms_without_adjacency(tmp_path: Path) -> None:
    db_path = tmp_path / "sessions.duckdb"
    conn = connect(db_path)
    initialize_schema(conn)

    index_source(conn, FIXTURE_DIR, incremental=False)
    matches = search_sessions(conn, "pytest failed", cwd="/tmp/repo", has_tests=True, limit=10)

    assert [match["session_id"] for match in matches] == ["session-1"]


def test_incremental_index_skips_unchanged_files(tmp_path: Path) -> None:
    db_path = tmp_path / "sessions.duckdb"
    conn = connect(db_path)
    initialize_schema(conn)

    first = index_source(conn, FIXTURE_DIR, incremental=True)
    second = index_source(conn, FIXTURE_DIR, incremental=True)

    assert first.files_indexed == 2
    assert second.files_indexed == 0


def test_duckdb_catalog_excludes_payload_tables(tmp_path: Path) -> None:
    db_path = tmp_path / "sessions.duckdb"
    conn = connect(db_path)
    initialize_schema(conn)

    index_source(conn, FIXTURE_DIR, incremental=False)
    table_names = {row[0] for row in conn.execute("SHOW TABLES").fetchall()}

    assert {"schema_info", "source_files", "sessions", "features", "session_search"} <= table_names
    assert "events" not in table_names
    assert "tool_calls" not in table_names
    assert "commands" not in table_names
    assert "raw_json" not in table_names
    assert "fts_entries" not in table_names


def test_bundle_and_export_details_are_reparsed_from_jsonl(tmp_path: Path) -> None:
    fixture_copy = tmp_path / "fixtures"
    shutil.copytree(FIXTURE_DIR, fixture_copy)
    db_path = tmp_path / "sessions.duckdb"
    conn = connect(db_path)
    initialize_schema(conn)

    index_source(conn, fixture_copy, incremental=False)
    session_path = fixture_copy / "sample-session.jsonl"
    lines = session_path.read_text(encoding="utf-8").splitlines()
    output_row = json.loads(lines[4])
    output_row["payload"]["output"] = "Exit code: 1\nFAILED tests/test_changed.py"
    lines[4] = json.dumps(output_row)
    session_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    bundle = get_session_bundle(conn, "session-1")
    markdown = render_review_markdown(conn, "session-1")

    assert any(
        command["output_excerpt"] == "Exit code: 1\nFAILED tests/test_changed.py"
        for command in bundle["commands"]
    )
    assert "FAILED tests/test_changed.py" in markdown
    assert "FAILED tests/test_example.py" not in markdown


def test_bundle_and_export_summary_are_reparsed_from_jsonl(tmp_path: Path) -> None:
    fixture_copy = tmp_path / "fixtures"
    shutil.copytree(FIXTURE_DIR, fixture_copy)
    db_path = tmp_path / "sessions.duckdb"
    conn = connect(db_path)
    initialize_schema(conn)

    index_source(conn, fixture_copy, incremental=False)
    session_path = fixture_copy / "sample-session.jsonl"
    lines = session_path.read_text(encoding="utf-8").splitlines()
    request_row = json.loads(lines[1])
    request_row["payload"]["content"][0]["text"] = "Please re-check the edited JSONL request"
    final_row = json.loads(lines[6])
    final_row["payload"]["content"][0]["text"] = "Edited JSONL final answer for export."
    lines[1] = json.dumps(request_row)
    lines[6] = json.dumps(final_row)
    session_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    bundle = get_session_bundle(conn, "session-1")
    markdown = render_review_markdown(conn, "session-1")

    assert bundle["session"]["first_user_request"] == "Please re-check the edited JSONL request"
    assert bundle["session"]["final_answer"] == "Edited JSONL final answer for export."
    assert "Please re-check the edited JSONL request" in markdown
    assert "Edited JSONL final answer for export." in markdown
    assert "Please fix tests with token [REDACTED]" not in markdown
    assert "Fixed and committed the change." not in markdown


def test_search_filters_use_duckdb_metadata_and_redacted_content(tmp_path: Path) -> None:
    db_path = tmp_path / "sessions.duckdb"
    conn = connect(db_path)
    initialize_schema(conn)
    index_source(conn, FIXTURE_DIR, incremental=False)

    matches = search_sessions(
        conn,
        "verification",
        cwd="/tmp/modern",
        since="2026-05-24T02:00:00Z",
        until="2026-05-24T02:30:00Z",
        has_tests=False,
        failed=False,
        limit=10,
    )
    failed_matches = search_sessions(conn, "pytest", has_tests=True, failed=True, limit=10)

    assert [match["session_id"] for match in matches] == ["session-2"]
    assert [match["session_id"] for match in failed_matches] == ["session-1"]
