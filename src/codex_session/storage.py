"""DuckDB storage for indexed Codex session metadata and redacted search text."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

import duckdb

from codex_session.models import ParsedSession
from codex_session.parser import parse_session_file

SCHEMA_VERSION = 2


def connect(db_path: Path) -> duckdb.DuckDBPyConnection:
    """Open a DuckDB connection and ensure the parent directory exists."""

    db_path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(db_path))


def open_storage(db_path: Path) -> duckdb.DuckDBPyConnection:
    """Open the DuckDB catalog used by the session index."""

    return connect(db_path)


def initialize_schema(conn: duckdb.DuckDBPyConnection) -> None:
    """Create the metadata and redacted search schema required by the CLI."""

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_info (
            version INTEGER NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS source_files (
            path VARCHAR PRIMARY KEY,
            mtime DOUBLE NOT NULL,
            size BIGINT NOT NULL,
            content_hash VARCHAR NOT NULL,
            indexed_at VARCHAR NOT NULL,
            parse_warnings VARCHAR NOT NULL DEFAULT '[]',
            session_id VARCHAR
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS sessions (
            id VARCHAR PRIMARY KEY,
            source_path VARCHAR NOT NULL,
            started_at VARCHAR,
            updated_at VARCHAR,
            cwd VARCHAR,
            repo_path VARCHAR,
            model VARCHAR,
            model_provider VARCHAR,
            title VARCHAR,
            first_user_request VARCHAR,
            final_answer VARCHAR,
            event_count INTEGER NOT NULL,
            status_guess VARCHAR
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS features (
            session_id VARCHAR PRIMARY KEY,
            has_tests_run BOOLEAN NOT NULL,
            has_failed_command BOOLEAN NOT NULL,
            has_file_changes BOOLEAN NOT NULL,
            has_git_commit BOOLEAN NOT NULL,
            used_apply_patch BOOLEAN NOT NULL,
            used_web BOOLEAN NOT NULL,
            final_claims_done BOOLEAN NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS session_search (
            session_id VARCHAR PRIMARY KEY,
            content VARCHAR NOT NULL
        )
        """
    )
    if conn.execute("SELECT COUNT(*) FROM schema_info").fetchone()[0] == 0:
        conn.execute("INSERT INTO schema_info(version) VALUES (?)", (SCHEMA_VERSION,))


def init_storage(conn: duckdb.DuckDBPyConnection) -> None:
    """Initialize the DuckDB storage schema."""

    initialize_schema(conn)


def upsert_parsed_session(
    conn: duckdb.DuckDBPyConnection,
    parsed: ParsedSession,
    *,
    mtime: float,
    size: int,
    content_hash: str,
    indexed_at: str,
) -> None:
    """Replace metadata and redacted search text for a parsed session.

    Detail records such as events, tool calls, commands, and raw JSON remain
    exclusively in the source JSONL file and are not persisted in DuckDB.
    """

    session = parsed.session
    source_path = str(session.source_path)
    conn.execute("BEGIN TRANSACTION")
    try:
        stale_ids = {
            row[0]
            for row in conn.execute(
                """
                SELECT id FROM sessions WHERE source_path = ?
                UNION
                SELECT session_id FROM source_files WHERE path = ? AND session_id IS NOT NULL
                UNION
                SELECT ?
                """,
                (source_path, source_path, session.session_id),
            ).fetchall()
            if row[0]
        }
        conn.execute("DELETE FROM source_files WHERE path = ?", (source_path,))
        for stale_id in stale_ids:
            _delete_session(conn, stale_id)
        conn.execute(
            """
            INSERT INTO source_files(
              path, mtime, size, content_hash, indexed_at, parse_warnings, session_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                source_path,
                mtime,
                size,
                content_hash,
                indexed_at,
                json.dumps(parsed.parse_warnings, ensure_ascii=False),
                session.session_id,
            ),
        )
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
                    feature.has_tests_run,
                    feature.has_failed_command,
                    feature.has_file_changes,
                    feature.has_git_commit,
                    feature.used_apply_patch,
                    feature.used_web,
                    feature.final_claims_done,
                ),
            )
        conn.execute(
            "INSERT INTO session_search(session_id, content) VALUES (?, ?)",
            (session.session_id, _search_document(parsed)),
        )
    except Exception:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def mark_source_indexed(
    conn: duckdb.DuckDBPyConnection,
    path: Path,
    *,
    mtime: float,
    size: int,
    content_hash: str,
    indexed_at: str,
    parse_warnings: list[str] | None = None,
    session_id: str | None = None,
) -> None:
    """Record source-file indexing metadata for callers that manage parsing separately."""

    conn.execute(
        """
        INSERT OR REPLACE INTO source_files(
          path, mtime, size, content_hash, indexed_at, parse_warnings, session_id
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            str(path),
            mtime,
            size,
            content_hash,
            indexed_at,
            json.dumps(parse_warnings or [], ensure_ascii=False),
            session_id,
        ),
    )


def source_file_is_current(
    conn: duckdb.DuckDBPyConnection, path: Path, *, mtime: float, size: int, content_hash: str
) -> bool:
    """Return whether an indexed source file matches the current file metadata."""

    row = conn.execute(
        "SELECT mtime, size, content_hash FROM source_files WHERE path = ?",
        (str(path),),
    ).fetchone()
    return bool(row and row[0] == mtime and row[1] == size and row[2] == content_hash)


def is_source_unchanged(
    conn: duckdb.DuckDBPyConnection, path: Path, *, mtime: float, size: int, content_hash: str
) -> bool:
    """Return whether the stored source metadata still matches the file."""

    return source_file_is_current(conn, path, mtime=mtime, size=size, content_hash=content_hash)


def search_sessions(
    conn: duckdb.DuckDBPyConnection,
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
    """Search sessions with redacted text matching and optional metadata filters."""

    query_terms = query.split()
    clauses = ["ss.content ILIKE ? ESCAPE '\\'" for _ in query_terms] or ["TRUE"]
    params: list[Any] = [f"%{_escape_like(term)}%" for term in query_terms]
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
        clauses.append("f.has_tests_run = TRUE")
    if failed:
        clauses.append("f.has_failed_command = TRUE")
    params.append(limit)
    cursor = conn.execute(
        f"""
        SELECT s.id AS session_id, s.started_at, s.updated_at, s.cwd, s.repo_path,
               s.first_user_request, s.final_answer, s.status_guess,
               f.has_tests_run, f.has_failed_command
        FROM sessions s
        JOIN session_search ss ON ss.session_id = s.id
        LEFT JOIN features f ON f.session_id = s.id
        WHERE {" AND ".join(clauses)}
        ORDER BY COALESCE(s.updated_at, s.started_at, '') DESC
        LIMIT ?
        """,
        params,
    )
    return _cursor_dicts(cursor)


def get_session_bundle(conn: duckdb.DuckDBPyConnection, session_id: str) -> dict[str, Any]:
    """Load one session and reparse its JSONL details for display or export."""

    session_cursor = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,))
    stored_session = _cursor_one_dict(session_cursor)
    if stored_session is None:
        raise KeyError(session_id)
    source_cursor = conn.execute(
        "SELECT * FROM source_files WHERE path = ?", (stored_session["source_path"],)
    )
    source = _cursor_one_dict(source_cursor) or {}
    parsed = parse_session_file(Path(stored_session["source_path"]))
    session = _session_record_dict(parsed.session)
    session["id"] = stored_session["id"]
    session["source_path"] = stored_session["source_path"]
    source["parse_warnings"] = json.dumps(parsed.parse_warnings, ensure_ascii=False)
    return {
        "session": session,
        "source": source,
        "features": _cursor_one_dict(
            conn.execute("SELECT * FROM features WHERE session_id = ?", (session_id,))
        )
        or {},
        "events": [_event_dict(event) for event in parsed.events],
        "tool_calls": [asdict(call) for call in parsed.tool_calls],
        "commands": [asdict(command) for command in parsed.commands],
    }


def database_stats(conn: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Return high-level indexed object counts."""

    return {
        "schema_version": conn.execute("SELECT version FROM schema_info LIMIT 1").fetchone()[0],
        "source_files": conn.execute("SELECT COUNT(*) FROM source_files").fetchone()[0],
        "sessions": conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0],
        "search_entries": conn.execute("SELECT COUNT(*) FROM session_search").fetchone()[0],
    }


def storage_stats(conn: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Return high-level DuckDB storage counts."""

    return database_stats(conn)


def _delete_session(conn: duckdb.DuckDBPyConnection, session_id: str) -> None:
    for table in ("sessions", "features", "session_search"):
        id_column = "id" if table == "sessions" else "session_id"
        conn.execute(f"DELETE FROM {table} WHERE {id_column} = ?", (session_id,))


def _search_document(parsed: ParsedSession) -> str:
    values: list[str] = []
    session = parsed.session
    for value in (session.first_user_request, session.final_answer, session.title):
        if value:
            values.append(value)
    for event in parsed.events:
        if event.content:
            values.append(event.content)
    for call in parsed.tool_calls:
        values.append(call.tool_name)
        if call.arguments_json:
            values.append(call.arguments_json)
        if call.result_excerpt:
            values.append(call.result_excerpt)
    for command in parsed.commands:
        values.append(command.command)
        if command.output_excerpt:
            values.append(command.output_excerpt)
    return "\n".join(values)


def _event_dict(event) -> dict[str, Any]:
    return {
        "session_id": event.session_id,
        "event_index": event.event_index,
        "timestamp": event.timestamp,
        "top_level_type": event.top_level_type,
        "payload_type": event.payload_type,
        "role": event.role,
        "content": event.content,
        "raw_json": event.raw_json,
    }


def _session_record_dict(session) -> dict[str, Any]:
    return {
        "id": session.session_id,
        "source_path": str(session.source_path),
        "started_at": session.started_at,
        "updated_at": session.updated_at,
        "cwd": session.cwd,
        "repo_path": session.repo_path,
        "model": session.model,
        "model_provider": session.model_provider,
        "title": session.title,
        "first_user_request": session.first_user_request,
        "final_answer": session.final_answer,
        "event_count": session.event_count,
        "status_guess": session.status_guess,
    }


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _cursor_dicts(cursor) -> list[dict[str, Any]]:
    columns = [column[0] for column in cursor.description]
    return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]


def _cursor_one_dict(cursor) -> dict[str, Any] | None:
    columns = [column[0] for column in cursor.description]
    row = cursor.fetchone()
    return None if row is None else dict(zip(columns, row, strict=True))
