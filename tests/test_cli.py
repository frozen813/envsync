"""Tests for the command-line interface."""

import os
import subprocess
import sys
import sysconfig
from pathlib import Path

import pytest

from envsync.cli import main


def _write(root: Path) -> None:
    (root / "app.py").write_text(
        'import os\nos.getenv("PORT", "3000")\nos.environ["DATABASE_URL"]\n',
        encoding="utf-8",
    )
    (root / ".env").write_text(
        "DATABASE_URL=postgres://app:horse-battery-staple-password@localhost/db\n"
        "API_TOKEN=do-not-leak-api-token-value\n",
        encoding="utf-8",
    )


def test_write_and_check(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    _write(tmp_path)
    output = tmp_path / ".env.example"
    with pytest.raises(SystemExit) as missing:
        main([str(tmp_path), "--check"])
    assert missing.value.code == 1
    error = capsys.readouterr().err
    assert "does not exist" in error
    assert "DATABASE_URL" in error
    assert "API_TOKEN" in error
    assert "horse-battery-staple-password" not in error
    assert "do-not-leak-api-token-value" not in error
    assert not output.exists()

    with pytest.raises(SystemExit) as wrote:
        main([str(tmp_path)])
    assert wrote.value.code == 0
    message = capsys.readouterr().out
    assert "Wrote" in message
    text = output.read_text(encoding="utf-8")
    assert "PORT=3000" in text
    assert "DATABASE_URL=" in text
    assert "API_TOKEN=" in text
    assert "horse-battery-staple-password" not in text
    assert "do-not-leak-api-token-value" not in text

    before = output.read_bytes()
    with pytest.raises(SystemExit) as ok:
        main([str(tmp_path), "--check"])
    assert ok.value.code == 0
    assert output.read_bytes() == before
    assert "up to date" in capsys.readouterr().out


def test_check_fails_on_secret_value_without_writing(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    _write(tmp_path)
    output = tmp_path / ".env.example"
    output.write_text("PORT=3000\nDATABASE_URL=\nAPI_TOKEN=do-not-leak-api-token-value\n", encoding="utf-8")
    before = output.read_bytes()
    with pytest.raises(SystemExit) as exc:
        main([str(tmp_path), "--check"])
    assert exc.value.code == 1
    error = capsys.readouterr().err
    assert "API_TOKEN" in error
    assert "do-not-leak-api-token-value" not in error
    assert output.read_bytes() == before


def test_check_reports_missing_keys_and_secret_values(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    _write(tmp_path)
    output = tmp_path / ".env.example"
    output.write_text(
        "PORT=3000\nAPI_TOKEN=do-not-leak-api-token-value\n",
        encoding="utf-8",
    )
    before = output.read_bytes()
    with pytest.raises(SystemExit) as exc:
        main([str(tmp_path), "--check"])
    assert exc.value.code == 1
    error = capsys.readouterr().err
    assert "missing keys" in error
    assert "DATABASE_URL" in error
    assert "look like secrets" in error
    assert "API_TOKEN" in error
    assert "do-not-leak-api-token-value" not in error
    assert output.read_bytes() == before


def test_custom_output_and_no_env(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    _write(tmp_path)
    output = tmp_path / "nested" / "env.example"
    with pytest.raises(SystemExit) as exc:
        main([str(tmp_path), "--no-env", "-o", str(output)])
    assert exc.value.code == 0
    text = output.read_text(encoding="utf-8")
    assert "PORT=3000" in text
    assert "DATABASE_URL=" in text
    assert "API_TOKEN" not in text
    capsys.readouterr()


def test_explicit_env_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    _write(tmp_path)
    custom = tmp_path / "config" / "production.env"
    custom.parent.mkdir()
    custom.write_text("ONLY_IN_CUSTOM=do-not-copy-this-value\n", encoding="utf-8")
    output = tmp_path / "out.example"
    with pytest.raises(SystemExit) as exc:
        main([str(tmp_path), "--env", str(custom), "-o", str(output)])
    assert exc.value.code == 0
    text = output.read_text(encoding="utf-8")
    assert "ONLY_IN_CUSTOM=" in text
    assert "do-not-copy-this-value" not in text
    assert "API_TOKEN" not in text
    capsys.readouterr()


def test_missing_root_exits_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    with pytest.raises(SystemExit) as exc:
        main([str(tmp_path / "missing")])
    assert exc.value.code == 2
    assert "not a directory" in capsys.readouterr().err


def test_help_and_version(capsys: pytest.CaptureFixture[str]):
    with pytest.raises(SystemExit) as help_exit:
        main(["--help"])
    assert help_exit.value.code == 0
    help_text = capsys.readouterr().out
    assert "--check" in help_text
    assert "--output" in help_text
    assert "--no-env" in help_text
    assert "never written" in help_text

    with pytest.raises(SystemExit) as version_exit:
        main(["--version"])
    assert version_exit.value.code == 0
    assert "envsync 0.1.0" in capsys.readouterr().out


def test_module_and_console_script(tmp_path: Path):
    _write(tmp_path)
    module = subprocess.run(
        [sys.executable, "-m", "envsync", str(tmp_path), "--check"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert module.returncode == 1
    assert "DATABASE_URL" in module.stderr
    assert "horse-battery-staple-password" not in module.stderr

    version = subprocess.run(
        [str(_console_script()), "--version"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert version.returncode == 0
    assert version.stdout.strip() == "envsync 0.1.0"


def _console_script() -> Path:
    """Return the envsync entry point installed for this interpreter."""
    name = "envsync.exe" if os.name == "nt" else "envsync"
    candidates: list[Path] = []
    schemes: list[str | None] = [None, f"{os.name}_user"]
    for scheme in schemes:
        scripts = sysconfig.get_path("scripts") if scheme is None else sysconfig.get_path("scripts", scheme)
        if scripts:
            candidates.append(Path(scripts) / name)
    candidates.append(Path(sys.executable).resolve().parent / name)
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    searched = ", ".join(str(path) for path in candidates)
    raise AssertionError(
        "envsync console script was not installed. "
        f"Looked in: {searched}. Install with pip install -e ."
    )


def test_empty_project_check(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    with pytest.raises(SystemExit) as exc:
        main([str(tmp_path), "--check"])
    assert exc.value.code == 0
    assert "No environment variables discovered" in capsys.readouterr().out
    assert not (tmp_path / ".env.example").exists()
