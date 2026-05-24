"""Shared data structures for parsed Codex session logs."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class SessionRecord:
    """Summary metadata for one Codex session."""

    session_id: str
    source_path: Path
    started_at: str | None = None
    updated_at: str | None = None
    cwd: str | None = None
    repo_path: str | None = None
    model: str | None = None
    model_provider: str | None = None
    title: str | None = None
    first_user_request: str | None = None
    final_answer: str | None = None
    event_count: int = 0
    status_guess: str | None = None


@dataclass(frozen=True)
class EventRecord:
    """Normalized and redacted representation of a JSONL event."""

    session_id: str
    event_index: int
    timestamp: str | None
    top_level_type: str
    payload_type: str | None
    role: str | None
    content: str | None
    raw_json: str


@dataclass(frozen=True)
class ToolCallRecord:
    """Tool call or tool result extracted from a Codex response item."""

    session_id: str
    event_index: int
    tool_name: str
    call_id: str | None
    arguments_json: str | None = None
    result_excerpt: str | None = None
    success_guess: bool | None = None


@dataclass(frozen=True)
class CommandRecord:
    """Shell command details derived from exec_command calls and outputs."""

    session_id: str
    event_index: int
    command: str
    exit_code: int | None = None
    output_excerpt: str | None = None
    is_test_command: bool = False
    failed: bool = False


@dataclass(frozen=True)
class FeatureRecord:
    """Boolean features used for filtering and review exports."""

    session_id: str
    has_tests_run: bool = False
    has_failed_command: bool = False
    has_file_changes: bool = False
    has_git_commit: bool = False
    used_apply_patch: bool = False
    used_web: bool = False
    final_claims_done: bool = False


@dataclass(frozen=True)
class ParsedSession:
    """A parsed session plus warnings and normalized child records."""

    session: SessionRecord
    events: list[EventRecord] = field(default_factory=list)
    tool_calls: list[ToolCallRecord] = field(default_factory=list)
    commands: list[CommandRecord] = field(default_factory=list)
    features: FeatureRecord | None = None
    parse_warnings: list[str] = field(default_factory=list)
    raw_source_metadata: dict[str, Any] = field(default_factory=dict)
