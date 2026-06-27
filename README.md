# agent-session-db

Local CUI tooling for indexing, searching, and exporting Codex session logs.

## What It Does

`codex-session` reads local Codex JSONL session logs, stores redacted searchable
metadata in a DuckDB catalog, and exports compact Markdown packets for later
review. Source JSONL files remain authoritative for detailed events, tool calls,
and commands; `show` and `export` re-read the source file instead of loading
those details from DuckDB tables.

It is local-only by default:

- Source logs: `~/.codex/sessions/**/*.jsonl`
- Catalog: `~/.codex-session-db/sessions.duckdb`
- No network calls are made by the tool itself.
- The catalog stores metadata, source-file fingerprints, derived feature flags,
  and redacted search text only.
- Stored search text and displayed output are redacted before
  persistence/output.

## Requirements

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)

## Quick Start

Run the CLI from this repository:

```bash
uv run codex-session doctor
uv run codex-session index --incremental
uv run codex-session search "pytest failed"
```

To install the command so it can be run without the `uv run` prefix, install
this repository as an editable uv tool:

```bash
uv tool install --editable /path/to/agent_session_db
codex-session doctor
```

With `--editable`, changes made in this repository are reflected by the
installed `codex-session` command without reinstalling.

Use a temporary or alternate DB with `--db`:

```bash
uv run codex-session --db /tmp/codex-sessions.duckdb index --source ~/.codex/sessions
```

## Commands

### Check Local State

```bash
uv run codex-session doctor
```

Shows the Codex sessions directory, DuckDB catalog path, schema version, source
file count, indexed session count, and search entry count.

### Index Sessions

```bash
uv run codex-session index
uv run codex-session index --incremental
uv run codex-session index --source ~/.codex/sessions/2026/05/24
uv run codex-session index --source path/to/session.jsonl
```

`--incremental` skips JSONL files whose path, size, mtime, and content hash have
not changed.

### Search Sessions

```bash
uv run codex-session search "commit policy"
uv run codex-session search "pytest" --has-tests
uv run codex-session search "Exit code" --failed --limit 10
uv run codex-session search "apply_patch" --repo /Users/yamashiro/source/agent_session_db
uv run codex-session search "verification" --json
```

Search uses DuckDB over redacted indexed text plus optional metadata filters:

- `--repo PATH`
- `--cwd PATH`
- `--since DATE`
- `--until DATE`
- `--has-tests`
- `--failed`
- `--limit N`
- `--json`

### Inspect One Session

```bash
uv run codex-session show SESSION_ID
uv run codex-session show SESSION_ID --json
```

### Export Review Markdown

```bash
uv run codex-session export SESSION_ID --format review-md
uv run codex-session export SESSION_ID --format review-md --output review.md
```

The `review-md` export is intentionally compact. It includes metadata, first
request, final answer, derived features, command summaries, tool calls, and parse
warnings. It does not export a full transcript by default.

## Data And Privacy

The indexer reads Codex logs but does not modify them. Before data is stored or
printed, the tool redacts common sensitive patterns such as:

- API-key-like strings
- `Authorization` header values
- mapping values whose keys include `token`, `password`, `secret`, or `api_key`

Because Codex logs can contain local file content and command output, treat the
source JSONL files, DuckDB catalog, and exported Markdown as sensitive local
artifacts. Redaction is applied before persistence and output, but metadata and
search excerpts can still include local context.

## Development

Install dependencies and run checks with uv:

```bash
uv run pytest -q
uv run ruff check .
git diff --check
```

Useful smoke test with fixture data:

```bash
uv run codex-session --db /tmp/codex-session-fixture.duckdb index --source tests/fixtures
uv run codex-session --db /tmp/codex-session-fixture.duckdb search "pytest" --json
uv run codex-session --db /tmp/codex-session-fixture.duckdb export session-1 --format review-md
```
