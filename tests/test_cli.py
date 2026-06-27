from pathlib import Path

from typer.testing import CliRunner

from codex_session.cli import app

FIXTURE_DIR = Path(__file__).parent / "fixtures"


def test_cli_index_search_show_and_export(tmp_path: Path) -> None:
    runner = CliRunner()
    db_path = tmp_path / "sessions.duckdb"

    index_result = runner.invoke(app, ["--db", str(db_path), "index", "--source", str(FIXTURE_DIR)])
    search_result = runner.invoke(app, ["--db", str(db_path), "search", "pytest", "--json"])
    show_result = runner.invoke(app, ["--db", str(db_path), "show", "session-1"])
    export_result = runner.invoke(
        app,
        ["--db", str(db_path), "export", "session-1", "--format", "review-md"],
    )

    assert index_result.exit_code == 0
    assert "Indexed 2 file" in index_result.stdout
    assert search_result.exit_code == 0
    assert '"session_id": "session-1"' in search_result.stdout
    assert show_result.exit_code == 0
    assert "session-1" in show_result.stdout
    assert export_result.exit_code == 0
    assert "# Codex Session Review" in export_result.stdout


def test_cli_defaults_to_duckdb_path_in_help() -> None:
    runner = CliRunner()

    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "sessions.duckdb" in result.stdout
    assert "DuckDB database path" in result.stdout
    assert "sqlite3" not in result.stdout
