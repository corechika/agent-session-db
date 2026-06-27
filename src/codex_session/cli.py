"""Typer command-line interface for Codex session search."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from codex_session.exporter import render_review_markdown
from codex_session.indexer import index_source
from codex_session.storage import (
    connect,
    database_stats,
    get_session_bundle,
    initialize_schema,
    search_sessions,
)

DEFAULT_DB = Path("~/.codex-session-db/sessions.duckdb")
DEFAULT_SOURCE = Path("~/.codex/sessions")

app = typer.Typer(no_args_is_help=True)


@app.callback()
def main(
    ctx: typer.Context,
    db: Annotated[
        Path,
        typer.Option("--db", help="DuckDB database path."),
    ] = DEFAULT_DB,
) -> None:
    """Configure shared CLI options."""

    ctx.obj = {"db": db.expanduser()}


@app.command()
def doctor(ctx: typer.Context) -> None:
    """Print local configuration and database counts."""

    db_path = _db_path(ctx)
    conn = _ready_connection(db_path)
    stats = database_stats(conn)
    typer.echo(f"Codex sessions dir: {DEFAULT_SOURCE.expanduser()}")
    typer.echo(f"Database: {db_path}")
    typer.echo(f"Schema version: {stats['schema_version']}")
    typer.echo(f"Source files: {stats['source_files']}")
    typer.echo(f"Sessions: {stats['sessions']}")
    typer.echo(f"Search entries: {stats['search_entries']}")


@app.command("index")
def index_command(
    ctx: typer.Context,
    source: Annotated[
        Path,
        typer.Option("--source", help="JSONL file or directory to index."),
    ] = DEFAULT_SOURCE,
    incremental: Annotated[
        bool,
        typer.Option("--incremental", help="Skip source files already indexed unchanged."),
    ] = False,
) -> None:
    """Index Codex JSONL sessions into the local database."""

    conn = _ready_connection(_db_path(ctx))
    result = index_source(conn, source.expanduser(), incremental=incremental)
    typer.echo(
        f"Indexed {result.files_indexed} file(s), skipped {result.files_skipped}, "
        f"sessions {result.sessions_indexed}."
    )
    for warning in result.warnings:
        typer.echo(f"Warning: {warning}", err=True)


@app.command()
def search(
    ctx: typer.Context,
    query: str,
    repo: Annotated[str | None, typer.Option("--repo")] = None,
    cwd: Annotated[str | None, typer.Option("--cwd")] = None,
    since: Annotated[str | None, typer.Option("--since")] = None,
    until: Annotated[str | None, typer.Option("--until")] = None,
    has_tests: Annotated[bool, typer.Option("--has-tests")] = False,
    failed: Annotated[bool, typer.Option("--failed")] = False,
    limit: Annotated[int, typer.Option("--limit")] = 20,
    as_json: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """Search indexed sessions by full text and metadata filters."""

    conn = _ready_connection(_db_path(ctx))
    results = search_sessions(
        conn,
        query,
        repo=repo,
        cwd=cwd,
        since=since,
        until=until,
        has_tests=has_tests,
        failed=failed,
        limit=limit,
    )
    if as_json:
        typer.echo(json.dumps(results, ensure_ascii=False, indent=2))
        return
    for row in results:
        typer.echo(
            f"{row['session_id']}  {row.get('started_at') or ''}  "
            f"{(row.get('first_user_request') or '')[:80]}"
        )


@app.command()
def show(
    ctx: typer.Context,
    session_id: str,
    as_json: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """Show one indexed session."""

    conn = _ready_connection(_db_path(ctx))
    bundle = get_session_bundle(conn, session_id)
    if as_json:
        typer.echo(json.dumps(bundle, ensure_ascii=False, indent=2))
        return
    session = bundle["session"]
    typer.echo(f"Session: {session['id']}")
    typer.echo(f"Source: {session['source_path']}")
    typer.echo(f"CWD: {session.get('cwd') or ''}")
    typer.echo("")
    typer.echo("First user request:")
    typer.echo(session.get("first_user_request") or "")
    typer.echo("")
    typer.echo("Final answer:")
    typer.echo(session.get("final_answer") or "")


@app.command("export")
def export_command(
    ctx: typer.Context,
    session_id: str,
    export_format: Annotated[
        str,
        typer.Option("--format", help="Export format. Only review-md is supported."),
    ] = "review-md",
    output: Annotated[Path | None, typer.Option("--output")] = None,
) -> None:
    """Export one session as compact review Markdown."""

    if export_format != "review-md":
        raise typer.BadParameter("Only --format review-md is supported.")
    conn = _ready_connection(_db_path(ctx))
    markdown = render_review_markdown(conn, session_id)
    if output is None:
        typer.echo(markdown, nl=False)
        return
    output.write_text(markdown, encoding="utf-8")


def _db_path(ctx: typer.Context) -> Path:
    return ctx.obj["db"]


def _ready_connection(db_path: Path):
    conn = connect(db_path)
    initialize_schema(conn)
    return conn
