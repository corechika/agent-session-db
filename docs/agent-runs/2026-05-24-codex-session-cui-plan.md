# Codex Session Search CUI A/B Implementation Plan

## Summary

Build a CUI tool named `codex-session` in this repository to index local Codex session logs and search/export them for later evaluation. This plan covers only the A/B system:

- A. indexer: read Codex session JSONL files and maintain a local search database.
- B. search/export CUI: search indexed sessions, inspect details, and export compact review Markdown.

Evaluation skills, LLM judging, smart semantic search, cron/launchd automation, vector search, and a web UI are out of scope for v1.

## Decisions

- Implementation repo: `/Users/yamashiro/source/agent_session_db`
- CLI name: `codex-session`
- Stack: Python, Typer, SQLite FTS5, uv, `pyproject.toml`
- Session source: `~/.codex/sessions/**/*.jsonl`
- Database path: `~/.codex-session-db/sessions.sqlite3`
- Stored data: redacted structured records plus redacted raw events
- Default export: compact Markdown intended for Codex/session-evaluator review

## CLI Interface

Implement these commands:

```bash
codex-session doctor
codex-session index
codex-session index --incremental
codex-session index --source PATH
codex-session search QUERY [--repo PATH] [--cwd PATH] [--since DATE] [--until DATE] [--has-tests] [--failed] [--limit N] [--json]
codex-session show SESSION_ID [--json]
codex-session export SESSION_ID --format review-md [--output PATH]
```

Command behavior:

- `doctor` reports the Codex sessions directory, DB path, schema version, indexed source count, session count, and event count.
- `index` scans JSONL source files and writes normalized, redacted records to SQLite.
- `index --incremental` skips unchanged files using path, mtime, size, and content hash.
- `search` uses SQLite FTS5 for full-text search and CLI options for metadata filters.
- `show` displays a human-readable session summary or JSON when requested.
- `export --format review-md` writes compact review Markdown to stdout by default, or to `--output`.

## Data Model

Use SQLite tables with these responsibilities:

- `source_files`: source path, mtime, size, content hash, indexed timestamp, parse warnings.
- `sessions`: session id, source path, started/updated timestamps, cwd, repo path, model/provider, title, first user request, final answer, event count, status guess.
- `events`: session id, event index, timestamp, top-level type, payload type, role, redacted content, redacted raw JSON.
- `tool_calls`: session id, event index, tool name, arguments JSON, result excerpt, success guess.
- `commands`: session id, command, exit code, output excerpt, test-command flag, failure flag.
- `features`: session id and derived booleans used for filtering and review.
- `fts_entries`: full-text content derived from messages, commands, tool names, result excerpts, first request, and final answer.

Derive at least these v1 features:

- `has_tests_run`
- `has_failed_command`
- `has_file_changes`
- `has_git_commit`
- `used_apply_patch`
- `used_web`
- `final_claims_done`

## Parsing And Redaction

Treat JSONL rows as Codex rollout events with top-level `timestamp`, `type`, and `payload`.

- Extract session metadata from `session_meta`.
- Extract role messages from `response_item` where `payload.type == "message"`.
- Extract tool calls from `response_item` where `payload.type == "function_call"`.
- Extract tool results from `response_item` where `payload.type == "function_call_output"`.
- Preserve unknown event types as redacted raw events instead of dropping them.
- If one JSONL line cannot be parsed, record a warning and continue indexing the rest of the file.

Apply redaction before storing or printing:

- API-key-like tokens
- `Authorization` header values
- values for key names containing `token`, `password`, `secret`, `api_key`, or similar

## Export Format

`review-md` should be compact and evaluation-oriented. Include:

- session metadata
- source log path
- first user request
- final answer
- important assistant responses
- tool call summary
- command summary, especially failed commands
- derived features
- parse warnings, if any

Do not export full transcripts by default.

## Implementation Steps

1. Create the uv Python project and Typer CLI entrypoint.
2. Add SQLite schema initialization and migration/version handling.
3. Implement redaction helpers with tests.
4. Implement JSONL discovery and incremental source-file tracking.
5. Implement parser and normalizer for Codex session JSONL rows.
6. Implement indexing into structured tables and FTS5.
7. Implement `doctor`, `index`, `search`, `show`, and `export`.
8. Add fixture JSONL files for representative Codex events and malformed rows.
9. Add unit and CLI smoke tests.
10. Verify against fixture data first, then manually test read-only indexing against real local Codex logs.

## Test Plan

Add tests for:

- parsing `session_meta`, message, function call, and function call output rows
- preserving unknown events as raw redacted events
- continuing after malformed JSONL rows
- redacting sensitive values before DB storage and export
- incremental indexing skipping unchanged files
- FTS search combined with metadata filters
- JSON output from `search` and `show`
- compact Markdown output from `export --format review-md`

Before commit, run the repository verification commands available at that point. Once the Python project exists, the expected commands are:

```bash
uv run pytest
uv run ruff check .
git diff --check
git diff --cached --check
```

## Assumptions

- v1 is local-only and does not send session data to external services.
- The indexer reads Codex session logs but never mutates them.
- Existing Codex state files such as `state_*.sqlite` and `session_index.jsonl` are intentionally ignored in v1.
- Evaluation will later be handled by a separate Codex skill that consumes `review-md` output.
- Smart search using Codex, embeddings, or reranking will be a later layer on top of this A/B foundation.
