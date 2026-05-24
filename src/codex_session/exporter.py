"""Review-oriented Markdown exports for indexed sessions."""

from __future__ import annotations

import json
import sqlite3

from codex_session.storage import get_session_bundle


def render_review_markdown(conn: sqlite3.Connection, session_id: str) -> str:
    """Render a compact Markdown packet for later Codex evaluation."""

    bundle = get_session_bundle(conn, session_id)
    session = bundle["session"]
    source = bundle["source"]
    features = bundle["features"]
    commands = bundle["commands"]
    tool_calls = bundle["tool_calls"]

    lines = [
        "# Codex Session Review",
        "",
        "## Metadata",
        "",
        f"- Session ID: `{session['id']}`",
        f"- Source: `{session['source_path']}`",
        f"- Started: {session.get('started_at') or ''}",
        f"- Updated: {session.get('updated_at') or ''}",
        f"- CWD: `{session.get('cwd') or ''}`",
        f"- Model: `{session.get('model') or ''}`",
        "",
        "## First User Request",
        "",
        session.get("first_user_request") or "",
        "",
        "## Final Answer",
        "",
        session.get("final_answer") or "",
        "",
        "## Features",
        "",
        "```json",
        json.dumps(features, ensure_ascii=False, indent=2, sort_keys=True),
        "```",
        "",
        "## Commands",
        "",
    ]
    if commands:
        for command in commands:
            lines.extend(
                [
                    f"- `{command['command']}`",
                    f"  - exit_code: {command.get('exit_code')}",
                    f"  - failed: {bool(command.get('failed'))}",
                    f"  - output: {command.get('output_excerpt') or ''}",
                ]
            )
    else:
        lines.append("- None")
    lines.extend(["", "## Tool Calls", ""])
    for call in tool_calls[:20]:
        lines.append(f"- {call['tool_name']} call_id={call.get('call_id') or ''}")
    if not tool_calls:
        lines.append("- None")
    warnings = json.loads(source.get("parse_warnings") or "[]") if source else []
    lines.extend(["", "## Parse Warnings", ""])
    if warnings:
        lines.extend(f"- {warning}" for warning in warnings)
    else:
        lines.append("- None")
    return "\n".join(lines) + "\n"
