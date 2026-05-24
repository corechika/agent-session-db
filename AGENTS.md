# Repository Working Rules

Common personal Codex rules live outside this repository. This file contains only repository-specific instructions.

## Project Overview

- Purpose: Repo-local templates and notes for long-running Codex work.
- Main stack: Markdown documentation only.
- Important directories:
  - `docs/agent-runs/`: tracked run notes and templates for long-running tasks.

## Verification

- Format: Not configured
- Lint: Not configured
- Typecheck: Not configured
- Test: Not configured
- Build: Not configured
- CI: Not configured

Until project-specific tooling is added, verify changes by reviewing rendered Markdown and checking `git diff`.

## Local Development

- Setup: Not configured
- Run: Not configured
- Useful commands:
  - `git status --short --branch`
  - `git diff --check`
  - `git diff --cached --check`

## Boundaries

- Do not add project stack, package manager, CI, or verification scripts without a clear repo requirement.
- Ask before:
  - destructive operations
  - deploys or external publishing
  - large dependency updates
  - changes involving secrets or production data

## Notes for Long-running Work

- Keep research, implementation, and verification notes separate.
- Store run notes in `docs/agent-runs/`.
- Start from `docs/agent-runs/agent-run-template.md` for new long-running tasks.
- Name run notes as `YYYY-MM-DD-task-name.md`.
- Update the active run note before implementation, after important findings, after verification, and before stopping.
- Record commands, results, current state, next step, and unresolved risks before stopping.
- Prefer repo-native verification commands over ad hoc commands when this repo gains project tooling.
