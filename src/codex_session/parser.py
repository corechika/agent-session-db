"""Parser for Codex session JSONL rollout files."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from codex_session.models import (
    CommandRecord,
    EventRecord,
    FeatureRecord,
    ParsedSession,
    SessionRecord,
    ToolCallRecord,
)
from codex_session.redaction import redact_mapping, redact_text

TEST_COMMAND_RE = re.compile(r"\b(pytest|ruff|npm\s+test|cargo\s+test|go\s+test|make\s+test)\b")
EXIT_CODE_RE = re.compile(r"(?:Exit code:|Process exited with code)\s*(-?\d+)")
DONE_RE = re.compile(r"\b(done|fixed|committed|complete|completed)\b|完了|修正", re.I)


def parse_session_file(path: Path) -> ParsedSession:
    """Parse one Codex JSONL session file into normalized records.

    Args:
        path: JSONL rollout file to read.

    Returns:
        A parsed session object. Malformed rows become parse warnings instead
        of aborting the whole file.
    """

    events: list[EventRecord] = []
    tool_calls: list[ToolCallRecord] = []
    commands: list[CommandRecord] = []
    warnings: list[str] = []
    session_id = path.stem
    started_at: str | None = None
    updated_at: str | None = None
    cwd: str | None = None
    model: str | None = None
    model_provider: str | None = None
    first_user_request: str | None = None
    final_answer: str | None = None
    all_searchable_text: list[str] = []

    pending_commands: dict[str, tuple[int, str, bool]] = {}

    with path.open(encoding="utf-8") as handle:
        for event_index, line in enumerate(handle):
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                warnings.append(f"line {event_index + 1}: malformed JSON: {exc.msg}")
                continue

            timestamp = row.get("timestamp")
            top_level_type = str(row.get("type", "unknown"))
            payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
            payload_type = payload.get("type")
            role = payload.get("role")

            if top_level_type == "session_meta":
                session_id = str(payload.get("id") or session_id)
                started_at = started_at or payload.get("timestamp") or timestamp
                cwd = cwd or payload.get("cwd")
                model = model or payload.get("model")
                model_provider = model_provider or payload.get("model_provider")

            content = _payload_content(payload)
            content = redact_text(content)
            if content:
                all_searchable_text.append(content)

            raw_json = json.dumps(redact_mapping(row), ensure_ascii=False, sort_keys=True)
            events.append(
                EventRecord(
                    session_id=session_id,
                    event_index=event_index,
                    timestamp=timestamp,
                    top_level_type=top_level_type,
                    payload_type=payload_type,
                    role=role,
                    content=content,
                    raw_json=raw_json,
                )
            )

            if payload_type == "user_message" and content and first_user_request is None:
                first_user_request = content
            if payload_type == "agent_message" and content:
                final_answer = content
            if (
                payload_type == "message"
                and role == "user"
                and content
                and first_user_request is None
            ):
                first_user_request = content
            if payload_type == "message" and role == "assistant" and content:
                final_answer = content

            if payload_type in {"function_call", "custom_tool_call", "tool_search_call"}:
                name = str(payload.get("name") or "function_call")
                call_id = payload.get("call_id")
                arguments = payload.get("arguments", payload.get("input"))
                redacted_arguments = redact_text(arguments) if isinstance(arguments, str) else None
                tool_calls.append(
                    ToolCallRecord(
                        session_id=session_id,
                        event_index=event_index,
                        tool_name=name,
                        call_id=call_id,
                        arguments_json=redacted_arguments,
                    )
                )
                command = _extract_command(arguments)
                if command:
                    redacted_command = redact_text(command) or command
                    is_test = bool(TEST_COMMAND_RE.search(redacted_command))
                    commands.append(
                        CommandRecord(
                            session_id=session_id,
                            event_index=event_index,
                            command=redacted_command,
                            is_test_command=is_test,
                        )
                    )
                    if call_id:
                        pending_commands[str(call_id)] = (event_index, redacted_command, is_test)
                    all_searchable_text.append(redacted_command)
                all_searchable_text.append(name)

            if payload_type in {
                "function_call_output",
                "custom_tool_call_output",
                "tool_search_output",
            }:
                output = redact_text(str(payload.get("output") or ""))
                exit_code = _extract_exit_code(output)
                success = None if exit_code is None else exit_code == 0
                call_id = payload.get("call_id")
                tool_calls.append(
                    ToolCallRecord(
                        session_id=session_id,
                        event_index=event_index,
                        tool_name="function_call_output",
                        call_id=call_id,
                        result_excerpt=_excerpt(output),
                        success_guess=success,
                    )
                )
                if output:
                    all_searchable_text.append(output)
                if call_id and str(call_id) in pending_commands:
                    _, command, is_test = pending_commands[str(call_id)]
                    commands.append(
                        CommandRecord(
                            session_id=session_id,
                            event_index=event_index,
                            command=command,
                            exit_code=exit_code,
                            output_excerpt=_excerpt(output),
                            is_test_command=is_test,
                            failed=bool(exit_code and exit_code != 0),
                        )
                    )

            if payload_type == "patch_apply_end":
                changes = payload.get("changes")
                if isinstance(changes, dict):
                    all_searchable_text.append("patch_apply_end")
                    all_searchable_text.extend(str(path) for path in changes)

            updated_at = timestamp or updated_at

    features = _derive_features(session_id, tool_calls, commands, final_answer, all_searchable_text)
    status_guess = "failed" if features.has_failed_command else "ok"
    session = SessionRecord(
        session_id=session_id,
        source_path=path,
        started_at=started_at,
        updated_at=updated_at,
        cwd=cwd,
        repo_path=cwd,
        model=model,
        model_provider=model_provider,
        first_user_request=first_user_request,
        final_answer=final_answer,
        event_count=len(events),
        status_guess=status_guess,
    )

    normalized_events = [
        EventRecord(
            session_id=session_id,
            event_index=event.event_index,
            timestamp=event.timestamp,
            top_level_type=event.top_level_type,
            payload_type=event.payload_type,
            role=event.role,
            content=event.content,
            raw_json=event.raw_json,
        )
        for event in events
    ]
    return ParsedSession(
        session=session,
        events=normalized_events,
        tool_calls=tool_calls,
        commands=commands,
        features=features,
        parse_warnings=warnings,
    )


def _payload_content(payload: dict[str, Any]) -> str | None:
    content = payload.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict):
                text = item.get("text") or item.get("content")
                if isinstance(text, str):
                    parts.append(text)
            elif isinstance(item, str):
                parts.append(item)
        return "\n".join(parts) if parts else None
    message = payload.get("message")
    if isinstance(message, str):
        return message
    return None


def _extract_command(arguments: Any) -> str | None:
    if isinstance(arguments, dict) and isinstance(arguments.get("cmd"), str):
        return arguments["cmd"]
    if not isinstance(arguments, str):
        return None
    try:
        parsed = json.loads(arguments)
    except json.JSONDecodeError:
        return None
    if isinstance(parsed, dict) and isinstance(parsed.get("cmd"), str):
        return parsed["cmd"]
    return None


def _extract_exit_code(output: str | None) -> int | None:
    if not output:
        return None
    match = EXIT_CODE_RE.search(output)
    if not match:
        return None
    return int(match.group(1))


def _excerpt(text: str | None, limit: int = 500) -> str | None:
    if text is None:
        return None
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _derive_features(
    session_id: str,
    tool_calls: list[ToolCallRecord],
    commands: list[CommandRecord],
    final_answer: str | None,
    searchable_text: list[str],
) -> FeatureRecord:
    joined = "\n".join(searchable_text)
    has_tests_run = any(command.is_test_command for command in commands) or bool(
        TEST_COMMAND_RE.search(joined)
    )
    has_failed_command = any(command.failed for command in commands) or "Exit code: 1" in joined
    has_file_changes = any("apply_patch" in call.tool_name for call in tool_calls)
    has_file_changes = has_file_changes or any(
        "patch_apply_end" in text for text in searchable_text
    )
    used_apply_patch = has_file_changes
    has_git_commit = any(command.command.strip().startswith("git commit") for command in commands)
    used_web = any(
        call.tool_name.startswith("web.") or call.tool_name == "web" for call in tool_calls
    )
    final_claims_done = bool(final_answer and DONE_RE.search(final_answer))
    return FeatureRecord(
        session_id=session_id,
        has_tests_run=has_tests_run,
        has_failed_command=has_failed_command,
        has_file_changes=has_file_changes,
        has_git_commit=has_git_commit,
        used_apply_patch=used_apply_patch,
        used_web=used_web,
        final_claims_done=final_claims_done,
    )
