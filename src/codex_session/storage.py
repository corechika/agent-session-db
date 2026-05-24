"""SQLite storage for indexed Codex sessions."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from codex_session.models import ParsedSession

SCHEMA_VERSION = 1


def connect(db_path: Path) -> sqlite3.Connection:
    """Open a SQLite connection and ensure the parent directory exists."""

    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def initialize_schema(conn: sqlite3.Connection) -> None:
    """Create or update the database schema required by the CLI."""

    conn.executescript(
        """
        PRAGMA foreign_keys = ON;

        CREATE TABLE IF NOT EXISTS schema_info (
            version INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS source_files (
            path TEXT PRIMARY KEY,
            mtime REAL NOT NULL,
            size INTEGER NOT NULL,
            content_hash TEXT NOT NULL,
            indexed_at TEXT NOT NULL,
            parse_warnings TEXT NOT NULL DEFAULT '[]'
        );

        CREATE TABLE IF NOT EXISTS sessions (
            id TEXT PRIMARY KEY,
            source_path TEXT NOT NULL,
            started_at TEXT,
            updated_at TEXT,
            cwd TEXT,
            repo_path TEXT,
            model TEXT,
            model_provider TEXT,
            title TEXT,
            first_user_request TEXT,
            final_answer TEXT,
            event_count INTEGER NOT NULL,
            status_guess TEXT,
            FOREIGN KEY(source_path) REFERENCES source_files(path)
        );

        CREATE TABLE IF NOT EXISTS events (
            session_id TEXT NOT NULL,
            event_index INTEGER NOT NULL,
            timestamp TEXT,
            top_level_type TEXT NOT NULL,
            payload_type TEXT,
            role TEXT,
            content TEXT,
            raw_json TEXT NOT NULL,
            PRIMARY KEY(session_id, event_index)
        );

        CREATE TABLE IF NOT EXISTS tool_calls (
            session_id TEXT NOT NULL,
            event_index INTEGER NOT NULL,
            tool_name TEXT NOT NULL,
            call_id TEXT,
            arguments_json TEXT,
            result_excerpt TEXT,
            success_guess INTEGER
        );

        CREATE TABLE IF NOT EXISTS commands (
            session_id TEXT NOT NULL,
            event_index INTEGER NOT NULL,
            command TEXT NOT NULL,
            exit_code INTEGER,
            output_excerpt TEXT,
            is_test_command INTEGER NOT NULL,
            failed INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS features (
            session_id TEXT PRIMARY KEY,
            has_tests_run INTEGER NOT NULL,
            has_failed_command INTEGER NOT NULL,
            has_file_changes INTEGER NOT NULL,
            has_git_commit INTEGER NOT NULL,
            used_apply_patch INTEGER NOT NULL,
            used_web INTEGER NOT NULL,
            final_claims_done INTEGER NOT NULL
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS fts_entries
        USING fts5(session_id UNINDEXED, kind UNINDEXED, content);
        """
    )
    if conn.execute("SELECT COUNT(*) FROM schema_info").fetchone()[0] == 0:
        conn.execute("INSERT INTO schema_info(version) VALUES (?)", (SCHEMA_VERSION,))
    conn.commit()


def upsert_parsed_session(
    conn: sqlite3.Connection,
    parsed: ParsedSession,
    *,
    mtime: float,
    size: int,
    content_hash: str,
    indexed_at: str,
) -> None:
    """Replace all indexed records for a parsed session in one transaction."""

    session = parsed.session
    source_path = str(session.source_path)
    with conn:
        conn.execute(
            """
            INSERT INTO source_files(path, mtime, size, content_hash, indexed_at, parse_warnings)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(path) DO UPDATE SET
              mtime = excluded.mtime,
              size = excluded.size,
              content_hash = excluded.content_hash,
              indexed_at = excluded.indexed_at,
              parse_warnings = excluded.parse_warnings
            """,
            (
                source_path,
                mtime,
                size,
                content_hash,
                indexed_at,
                json.dumps(parsed.parse_warnings, ensure_ascii=False),
            ),
        )
        _delete_session(conn, session.session_id)
        conn.execute(
            """
            INSERT INTO sessions(
              id, source_path, started_at, updated_at, cwd, repo_path, model, model_provider,
              title, first_user_request, final_answer, event_count, status_guess
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session.session_id,
                source_path,
                session.started_at,
                session.updated_at,
                session.cwd,
                session.repo_path,
                session.model,
                session.model_provider,
                session.title,
                session.first_user_request,
                session.final_answer,
                session.event_count,
                session.status_guess,
            ),
        )
        conn.executemany(
            """
            INSERT INTO events(
              session_id, event_index, timestamp, top_level_type,
              payload_type, role, content, raw_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    event.session_id,
                    event.event_index,
                    event.timestamp,
                    event.top_level_type,
                    event.payload_type,
                    event.role,
                    event.content,
                    event.raw_json,
                )
                for event in parsed.events
            ],
        )
        conn.executemany(
            """
            INSERT INTO tool_calls(
              session_id, event_index, tool_name, call_id,
              arguments_json, result_excerpt, success_guess
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    call.session_id,
                    call.event_index,
                    call.tool_name,
                    call.call_id,
                    call.arguments_json,
                    call.result_excerpt,
                    _bool_or_none(call.success_guess),
                )
                for call in parsed.tool_calls
            ],
        )
        conn.executemany(
            """
            INSERT INTO commands(
              session_id, event_index, command, exit_code, output_excerpt, is_test_command, failed
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    command.session_id,
                    command.event_index,
                    command.command,
                    command.exit_code,
                    command.output_excerpt,
                    int(command.is_test_command),
                    int(command.failed),
                )
                for command in parsed.commands
            ],
        )
        if parsed.features is not None:
            feature = parsed.features
            conn.execute(
                """
                INSERT INTO features(
                  session_id, has_tests_run, has_failed_command, has_file_changes, has_git_commit,
                  used_apply_patch, used_web, final_claims_done
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    feature.session_id,
                    int(feature.has_tests_run),
                    int(feature.has_failed_command),
                    int(feature.has_file_changes),
                    int(feature.has_git_commit),
                    int(feature.used_apply_patch),
                    int(feature.used_web),
                    int(feature.final_claims_done),
                ),
            )
        _insert_fts_entries(conn, parsed)


def source_file_is_current(
    conn: sqlite3.Connection, path: Path, *, mtime: float, size: int, content_hash: str
) -> bool:
    """Return whether an indexed source file matches the current file metadata."""

    row = conn.execute(
        "SELECT mtime, size, content_hash FROM source_files WHERE path = ?",
        (str(path),),
    ).fetchone()
    return bool(
        row
        and row["mtime"] == mtime
        and row["size"] == size
        and row["content_hash"] == content_hash
    )


def search_sessions(
    conn: sqlite3.Connection,
    query: str,
    *,
    repo: str | None = None,
    cwd: str | None = None,
    since: str | None = None,
    until: str | None = None,
    has_tests: bool = False,
    failed: bool = False,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Search sessions with FTS and optional metadata filters."""

    clauses = ["s.id IN (SELECT session_id FROM fts_entries WHERE fts_entries MATCH ?)"]
    params: list[Any] = [query]
    if repo:
        clauses.append("s.repo_path = ?")
        params.append(repo)
    if cwd:
        clauses.append("s.cwd = ?")
        params.append(cwd)
    if since:
        clauses.append("s.started_at >= ?")
        params.append(since)
    if until:
        clauses.append("s.started_at <= ?")
        params.append(until)
    if has_tests:
        clauses.append("f.has_tests_run = 1")
    if failed:
        clauses.append("f.has_failed_command = 1")
    params.append(limit)
    rows = conn.execute(
        f"""
        SELECT s.id AS session_id, s.started_at, s.updated_at, s.cwd, s.repo_path,
               s.first_user_request, s.final_answer, s.status_guess,
               f.has_tests_run, f.has_failed_command
        FROM sessions s
        LEFT JOIN features f ON f.session_id = s.id
        WHERE {" AND ".join(clauses)}
        ORDER BY COALESCE(s.updated_at, s.started_at, '') DESC
        LIMIT ?
        """,
        params,
    ).fetchall()
    return [_row_to_dict(row) for row in rows]


def get_session_bundle(conn: sqlite3.Connection, session_id: str) -> dict[str, Any]:
    """Load one session and its related records for display or export."""

    session = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
    if session is None:
        raise KeyError(session_id)
    source = conn.execute(
        "SELECT * FROM source_files WHERE path = ?", (session["source_path"],)
    ).fetchone()
    return {
        "session": _row_to_dict(session),
        "source": _row_to_dict(source) if source else {},
        "features": _row_to_dict(
            conn.execute("SELECT * FROM features WHERE session_id = ?", (session_id,)).fetchone()
        ),
        "events": [
            _row_to_dict(row)
            for row in conn.execute(
                "SELECT * FROM events WHERE session_id = ? ORDER BY event_index", (session_id,)
            )
        ],
        "tool_calls": [
            _row_to_dict(row)
            for row in conn.execute(
                "SELECT * FROM tool_calls WHERE session_id = ? ORDER BY event_index", (session_id,)
            )
        ],
        "commands": [
            _row_to_dict(row)
            for row in conn.execute(
                "SELECT * FROM commands WHERE session_id = ? ORDER BY event_index", (session_id,)
            )
        ],
    }


def database_stats(conn: sqlite3.Connection) -> dict[str, int]:
    """Return high-level indexed object counts."""

    return {
        "schema_version": conn.execute("SELECT version FROM schema_info LIMIT 1").fetchone()[0],
        "source_files": conn.execute("SELECT COUNT(*) FROM source_files").fetchone()[0],
        "sessions": conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0],
        "events": conn.execute("SELECT COUNT(*) FROM events").fetchone()[0],
    }


def _delete_session(conn: sqlite3.Connection, session_id: str) -> None:
    for table in ("sessions", "events", "tool_calls", "commands", "features"):
        id_column = "id" if table == "sessions" else "session_id"
        conn.execute(f"DELETE FROM {table} WHERE {id_column} = ?", (session_id,))
    conn.execute("DELETE FROM fts_entries WHERE session_id = ?", (session_id,))


def _insert_fts_entries(conn: sqlite3.Connection, parsed: ParsedSession) -> None:
    rows: list[tuple[str, str, str]] = []
    session = parsed.session
    for kind, value in (
        ("first_user_request", session.first_user_request),
        ("final_answer", session.final_answer),
    ):
        if value:
            rows.append((session.session_id, kind, value))
    for event in parsed.events:
        if event.content:
            kind = event.role or event.payload_type or "event"
            rows.append((session.session_id, kind, event.content))
    for call in parsed.tool_calls:
        rows.append((session.session_id, "tool", call.tool_name))
        if call.arguments_json:
            rows.append((session.session_id, "tool_arguments", call.arguments_json))
        if call.result_excerpt:
            rows.append((session.session_id, "tool_result", call.result_excerpt))
    for command in parsed.commands:
        rows.append((session.session_id, "command", command.command))
        if command.output_excerpt:
            rows.append((session.session_id, "command_output", command.output_excerpt))
    conn.executemany(
        "INSERT INTO fts_entries(session_id, kind, content) VALUES (?, ?, ?)",
        rows,
    )


def _bool_or_none(value: bool | None) -> int | None:
    return None if value is None else int(value)


def _row_to_dict(row: sqlite3.Row | None) -> dict[str, Any]:
    return {} if row is None else dict(row)
