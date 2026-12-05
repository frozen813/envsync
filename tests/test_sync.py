"""Tests for merging names into a safe example file."""

from pathlib import Path

from envsync.dotenv import parse_dotenv
from envsync.sync import build_example, sync_directory, write_example


def _project(tmp_path: Path) -> Path:
    (tmp_path / "app.py").write_text(
        "\n".join(
            [
                "import os",
                'url = os.environ["DATABASE_URL"]',
                'port = os.getenv("PORT", "3000")',
                'debug = os.getenv("DEBUG", "false")',
                'token = os.getenv("HARDCODED_TOKEN", "not-a-real-token-value-1234567890")',
                'greeting = os.getenv("GREETING", "hello world")',
                "",
            ]
        ),
        encoding="utf-8",
    )
    (tmp_path / "web.ts").write_text(
        'export const region = process.env.AWS_REGION || "us-east-1";\n',
        encoding="utf-8",
    )
    (tmp_path / ".env").write_text(
        "\n".join(
            [
                "DATABASE_URL=postgres://app:horse-battery-staple-password@localhost:5432/appdb",
                "SECRET_KEY=do-not-leak-secret-key-value",
                "API_TOKEN=do-not-leak-api-token-value",
                "CACHE_URL=redis://localhost:6379/0",
                "PORT=9999",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return tmp_path


def test_generated_example_has_keys_and_does_not_leak_env_values(tmp_path: Path):
    root = _project(tmp_path)
    result = sync_directory(root, root / ".env.example", root / ".env")
    text = result.content
    for key in (
        "API_TOKEN=",
        "AWS_REGION=us-east-1",
        "CACHE_URL=",
        "DATABASE_URL=",
        "DEBUG=false",
        "GREETING=\"hello world\"",
        "HARDCODED_TOKEN=",
        "PORT=3000",
        "SECRET_KEY=",
    ):
        assert key in text
    for leaked in (
        "horse-battery-staple-password",
        "do-not-leak-secret-key-value",
        "do-not-leak-api-token-value",
        "redis://localhost:6379/0",
        "9999",
        "not-a-real-token-value-1234567890",
    ):
        assert leaked not in text
    assert result.missing == [
        "API_TOKEN",
        "AWS_REGION",
        "CACHE_URL",
        "DATABASE_URL",
        "DEBUG",
        "GREETING",
        "HARDCODED_TOKEN",
        "PORT",
        "SECRET_KEY",
    ]


def test_existing_example_preserves_comments_order_and_safe_values(tmp_path: Path):
    existing = "\n".join(
        [
            "# Database connection",
            "DATABASE_URL=postgres://localhost/db",
            "",
            "# Server",
            "PORT=8080",
            "CUSTOM=keep-me",
            "",
        ]
    )
    discovered = {"PORT": "3000", "DEBUG": "false", "DATABASE_URL": None}
    content, missing, secret_keys = build_example(existing, discovered, ["API_TOKEN"])
    assert secret_keys == []
    assert missing == ["API_TOKEN", "DEBUG"]
    assert content == "\n".join(
        [
            "# Database connection",
            "DATABASE_URL=postgres://localhost/db",
            "",
            "# Server",
            "PORT=8080",
            "CUSTOM=keep-me",
            "",
            "API_TOKEN=",
            "DEBUG=false",
            "",
        ]
    )


def test_secret_example_values_are_blanked_and_reported():
    existing = "API_TOKEN=do-not-leak-api-token-value\nPORT=3000\n"
    content, missing, secret_keys = build_example(existing, {"PORT": "3000"}, [])
    assert missing == []
    assert secret_keys == ["API_TOKEN"]
    assert content == "API_TOKEN=\nPORT=3000\n"
    assert "do-not-leak-api-token-value" not in content


def test_crlf_and_idempotent_rewrite():
    existing = "PORT=3000\r\n# keep\r\n"
    content, missing, secret_keys = build_example(existing, {"PORT": "1"}, ["EXTRA"])
    assert missing == ["EXTRA"]
    assert secret_keys == []
    assert content == "PORT=3000\r\n# keep\r\n\r\nEXTRA=\r\n"
    again, missing_again, secret_again = build_example(content, {"PORT": "1"}, ["EXTRA"])
    assert again == content
    assert missing_again == []
    assert secret_again == []


def test_write_is_idempotent_and_skips_output_file(tmp_path: Path):
    root = _project(tmp_path)
    output = root / ".env.example"
    first = sync_directory(root, output, root / ".env")
    write_example(output, first.content)
    second = sync_directory(root, output, root / ".env")
    assert second.content == first.content
    assert second.missing == []
    assert second.secret_keys == []
    # The example file is not scanned as source even if someone gives it a
    # source suffix and a matching pattern.
    code_output = root / "generated.py"
    code_output.write_text('import os\nos.getenv("SHOULD_NOT_RESCAN")\n', encoding="utf-8")
    rescanned = sync_directory(root, code_output, root / ".env")
    names = {
        line.name
        for line in parse_dotenv(rescanned.content)
        if line.kind == "key" and line.name
    }
    assert "SHOULD_NOT_RESCAN" not in names
