"""The committed sample app is the fixture the README tells people to run."""

import shutil
from pathlib import Path

import pytest

from envsync.cli import main
from envsync.sync import sync_directory

REPO = Path(__file__).resolve().parents[1]
EXAMPLE = REPO / "examples" / "sample-app"

LEAKED = (
    "horse-battery-staple-password",
    "do-not-leak-secret-key-value",
    "do-not-leak-api-token-value",
    "redis://localhost:6379/0",
    "9999",
    "not-a-real-token-value-1234567890",
    "FROM_COMMENT",
    "FROM_STRING",
    "FROM_PY_COMMENT",
    "FROM_PY_STRING",
)


def test_checked_in_example_matches_tool_and_leaks_nothing():
    example = EXAMPLE / ".env.example"
    result = sync_directory(EXAMPLE, example, EXAMPLE / ".env")
    text = example.read_text(encoding="utf-8")
    assert result.content == text
    assert result.missing == []
    assert result.secret_keys == []
    for leaked in LEAKED:
        assert leaked not in text
    assert "PORT=3000" in text
    assert "API_TOKEN=" in text
    assert "CACHE_URL=" in text
    assert "HARDCODED_TOKEN=" in text


def test_readme_check_command_passes(capsys: pytest.CaptureFixture[str]):
    with pytest.raises(SystemExit) as exc:
        main([str(EXAMPLE), "--check"])
    assert exc.value.code == 0
    assert "up to date" in capsys.readouterr().out


def test_check_fails_when_sample_example_loses_a_key(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    dest = tmp_path / "sample-app"
    shutil.copytree(EXAMPLE, dest)
    example = dest / ".env.example"
    kept = [line for line in example.read_text(encoding="utf-8").splitlines() if not line.startswith("PORT=")]
    example.write_text("\n".join(kept) + "\n", encoding="utf-8")
    before = example.read_bytes()
    with pytest.raises(SystemExit) as exc:
        main([str(dest), "--check"])
    assert exc.value.code == 1
    error = capsys.readouterr().err
    assert "PORT" in error
    assert "horse-battery-staple-password" not in error
    assert example.read_bytes() == before
