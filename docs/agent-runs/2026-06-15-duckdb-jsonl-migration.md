# Agent Run: DuckDB JSONL Migration

## Goal

Migrate the local Codex session catalog from a SQLite database that stores normalized session payload rows to a DuckDB catalog where source JSONL files remain authoritative for detailed session data.

The intended end state is:

- Metadata and search indexes live in DuckDB.
- Source JSONL remains the source of truth for event, tool call, and command details.
- `show` and `export` re-read JSONL through `get_session_bundle` instead of relying on persisted detail rows.
- Documentation later reflects the JSONL-backed DuckDB design instead of SQLite/FTS5.

## Scope

- In scope:
  - Record the research checkpoint and proposed migration plan.
  - Capture known current behavior and implementation constraints.
  - List verification commands for the eventual code change.
- Out of scope:
  - Editing source code, tests, README, `pyproject.toml`, or lockfile in this checkpoint.
  - Adding the DuckDB dependency in this checkpoint.
  - Changing the CLI, indexer, storage schema, search behavior, or export behavior in this checkpoint.

## Context

- Repo: `/Users/yamashiro/source/agent_session_db`
- Branch: `main`
- Started: 2026-06-15
- Related issue/PR: Not linked

## Research

### Relevant files

- `src/codex_session/storage.py`
- `docs/agent-runs/2026-05-24-codex-session-cui-plan.md`
- `README.md`
- `pyproject.toml`
- `uv.lock`

### Current behavior

- The CLI currently opens the default SQLite database at `~/.codex-session-db/sessions.sqlite3`.
- The indexer parses Codex session JSONL files and upserts normalized records into the database.
- Search uses SQLite FTS5 over indexed session content.
- `show` and `export` load detailed session data from persisted database rows.
- README and older planning notes still describe a SQLite/FTS5-backed index.

### Findings

- Current SQLite storage defines these tables in `src/codex_session/storage.py`:
  - `schema_info`
  - `source_files`
  - `sessions`
  - `events`
  - `tool_calls`
  - `commands`
  - `features`
  - `fts_entries`
- There is a design conflict with the migration goal:
  - `events.raw_json`, `tool_calls`, and `commands` persist detailed session payload rows.
  - The DuckDB migration goal requires source JSONL to remain authoritative for those details.
- The desired DuckDB shape keeps only metadata and search-oriented tables:
  - `schema_info`
  - `source_files`
  - `sessions`
  - `features`
  - `session_search`
  - `search_entries`
- Detailed event, tool call, and command rows should not be persisted in DuckDB.
- `get_session_bundle` should re-read the source JSONL file when `show` or `export` needs detailed session contents.
- README must be updated later to remove SQLite/FTS5 wording and describe the JSONL-backed DuckDB catalog.

### Open questions

- Exact DuckDB file path and extension naming should be confirmed during implementation. Proposed default is a `.duckdb` catalog under the existing app data directory.
- Search implementation details should be selected during implementation because DuckDB does not provide the same built-in FTS5 API as SQLite.
- The migration path for existing `sessions.sqlite3` files is not defined in this checkpoint.

## Implementation Plan

1. Add a DuckDB dependency in `pyproject.toml` and update `uv.lock`.
2. Change the default catalog path from `sessions.sqlite3` to a `.duckdb` file.
3. Replace SQLite connection and schema initialization with DuckDB equivalents.
4. Keep metadata/search tables only:
   - `schema_info`
   - `source_files`
   - `sessions`
   - `features`
   - `session_search`
   - `search_entries`
5. Remove persistence of detailed `events`, `tool_calls`, and `commands` rows.
6. Adjust indexing so JSONL parsing updates metadata, derived features, and search entries while leaving detailed payloads in the source file.
7. Update `get_session_bundle` so `show` and `export` re-read JSONL details from the source path recorded in `source_files` or `sessions`.
8. Update search to query DuckDB metadata/search tables and return the same CLI-facing results where practical.
9. Update README after implementation to describe the JSONL-backed DuckDB catalog and remove SQLite/FTS5 wording.
10. Add or update tests around:
    - DuckDB schema initialization
    - indexing metadata without persisting detailed rows
    - JSONL re-read behavior for `show` and `export`
    - search result compatibility
    - default catalog path behavior

## Changes

- Added this run note only.
- No source code, tests, README, `pyproject.toml`, or lockfile changes are part of this checkpoint.

## Verification

Commands to run for the eventual migration implementation:

- Format: Not configured
- Lint: `uv run ruff check .`
- Typecheck: Not configured
- Test: `uv run pytest -q`
- Build: Not configured
- Whitespace: `git diff --check`
- Staged whitespace: `git diff --cached --check`
- CI: Not configured

For this documentation-only checkpoint:

- `git diff --check`
- `git diff --cached --check`
- `git status --short --branch`

## Current State

- Research summaries have been consolidated into this active run note.
- The repository still uses the existing SQLite-backed implementation.
- The README still needs a later update after the DuckDB migration is implemented.
- No implementation has started in this checkpoint.

## Next Step

Begin the implementation phase in a separate change by updating dependencies and storage code for a DuckDB catalog, while keeping JSONL as the authoritative source for detailed session payloads.

## Final Notes

- This commit is intentionally limited to the documentation checkpoint.
- The next implementation agent should re-check `AGENTS.md`, this run note, current `git status`, and the relevant storage/indexer/search/export code before editing files.
