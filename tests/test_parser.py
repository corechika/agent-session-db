from pathlib import Path

from codex_session.parser import parse_session_file

FIXTURE = Path(__file__).parent / "fixtures" / "sample-session.jsonl"
CURRENT_SHAPES = Path(__file__).parent / "fixtures" / "current-shapes.jsonl"


def test_parse_session_file_extracts_messages_tools_and_warnings() -> None:
    parsed = parse_session_file(FIXTURE)

    assert parsed.session.session_id == "session-1"
    assert parsed.session.cwd == "/tmp/repo"
    assert parsed.session.first_user_request == "Please fix tests with token [REDACTED]"
    assert parsed.session.final_answer == "Fixed and committed the change."
    assert parsed.parse_warnings
    assert any(event.top_level_type == "mystery_event" for event in parsed.events)
    assert len(parsed.tool_calls) == 3


def test_parse_session_file_derives_features() -> None:
    parsed = parse_session_file(FIXTURE)

    assert parsed.features.has_tests_run is True
    assert parsed.features.has_failed_command is True
    assert parsed.features.has_file_changes is True
    assert parsed.features.used_apply_patch is True
    assert parsed.features.final_claims_done is True


def test_parse_session_file_uses_event_messages_and_patch_events() -> None:
    parsed = parse_session_file(CURRENT_SHAPES)

    assert parsed.session.session_id == "session-2"
    assert parsed.session.first_user_request == "Search sessions that skipped verification"
    assert parsed.session.final_answer == "Done, saved the implementation."
    assert parsed.features.has_file_changes is True
    assert parsed.features.final_claims_done is True
    assert any(call.tool_name == "functions.exec_command" for call in parsed.tool_calls)
    assert any(
        command.command == "git diff --check" and command.exit_code == 0
        for command in parsed.commands
    )
