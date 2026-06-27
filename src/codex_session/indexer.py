"""Index Codex session JSONL files into local storage."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from codex_session.parser import parse_session_file
from codex_session.storage import source_file_is_current, upsert_parsed_session


@dataclass(frozen=True)
class IndexResult:
    """Summary of an indexing run."""

    files_seen: int
    files_indexed: int
    files_skipped: int
    sessions_indexed: int
    warnings: list[str]


def index_source(conn, source: Path, *, incremental: bool = False) -> IndexResult:
    """Index all JSONL files under a file or directory source."""

    files = list(_discover_jsonl_files(source))
    indexed = 0
    skipped = 0
    warnings: list[str] = []
    for path in files:
        stat = path.stat()
        content_hash = _sha256(path)
        if incremental and source_file_is_current(
            conn, path, mtime=stat.st_mtime, size=stat.st_size, content_hash=content_hash
        ):
            skipped += 1
            continue
        parsed = parse_session_file(path)
        warnings.extend(f"{path}: {warning}" for warning in parsed.parse_warnings)
        upsert_parsed_session(
            conn,
            parsed,
            mtime=stat.st_mtime,
            size=stat.st_size,
            content_hash=content_hash,
            indexed_at=datetime.now(UTC).isoformat(),
        )
        indexed += 1
    return IndexResult(
        files_seen=len(files),
        files_indexed=indexed,
        files_skipped=skipped,
        sessions_indexed=indexed,
        warnings=warnings,
    )


def _discover_jsonl_files(source: Path):
    if source.is_file() and source.suffix == ".jsonl":
        yield source
        return
    if source.is_dir():
        yield from sorted(source.rglob("*.jsonl"))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
