# Agent Run: long-running-template-setup

## Goal

Create a repo-local template structure for long-running Codex work.

## Scope

- In scope: repo working rules, run-note directory guide, reusable run-note template, this setup note.
- Out of scope: project stack setup, package manager files, CI, automated verification scripts.

## Context

- Repo: `/Users/yamashiro/source/agent_session_db`
- Branch: `main`
- Started: 2026-05-24
- Related issue/PR: None

## Research

### Relevant files

- No tracked project files existed before this task.
- Personal bootstrap templates reviewed from the local Codex skill assets.

### Current behavior

- The repository was an empty initialized git repository with no configured verification commands.

### Findings

- `inspect_repo.py` detected no key files, package scripts, Python tools, CI workflows, or verification command candidates.
- Because no project stack is present, `scripts/check.sh`, CI, package files, and stack-specific commands should not be invented.

### Open questions

- Future project stack and automated verification commands are not yet known.

## Implementation Plan

- Add `AGENTS.md` with repo-specific working rules and unknown verification commands.
- Add `docs/agent-runs/README.md` to define the long-running note location and expectations.
- Add `docs/agent-runs/agent-run-template.md` as the reusable note template.
- Add this run note to record the setup work.

## Changes

- Added `AGENTS.md`.
- Added `docs/agent-runs/README.md`.
- Added `docs/agent-runs/agent-run-template.md`.
- Added `docs/agent-runs/2026-05-24-long-running-template-setup.md`.

## Verification

- Format: Manual Markdown review completed.
- Whitespace: `git diff --cached --check` passed.
- Lint: Not configured.
- Typecheck: Not configured.
- Test: Not configured.
- Build: Not configured.
- CI: Not configured.

## Current State

- Implementation complete; staged diff checks passed.

## Next Step

- Commit the setup files.

## Final Notes

- No project stack exists yet, so no automated project verification commands were added.
