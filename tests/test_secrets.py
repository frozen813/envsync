"""Tests for the decision of which values may be written."""

from envsync.secrets import format_value, is_secret


def test_safe_placeholders_are_not_secrets():
    samples = [
        ("PORT", "3000"),
        ("DEBUG", "false"),
        ("LOG_LEVEL", "info"),
        ("VITE_API_URL", "http://localhost:8000"),
        ("VITE_MODE", "development"),
        ("AWS_REGION", "us-east-1"),
        ("FEATURE_FLAG", "off"),
        ("APP_NAME", "sample"),
        ("WEB_CONCURRENCY", "1"),
        ("DATABASE_URL", "postgres://localhost:5432/app"),
        ("CACHE_URL", "redis://localhost:6379/0"),
        ("GREETING", "hello world"),
        ("SECRET_KEY", "changeme"),
        ("API_TOKEN", "your-token"),
        ("AUTHOR_NAME", "Ada"),
        ("EMPTY", ""),
    ]
    for key, value in samples:
        assert not is_secret(value, key=key), (key, value)


def test_unsafe_values_are_secrets():
    assert is_secret(
        "postgres://app:horse-battery-staple-password@localhost:5432/appdb",
        key="DATABASE_URL",
    )
    assert is_secret("not-a-real-token-value-1234567890", key="HARDCODED_TOKEN")
    assert is_secret("do-not-leak-secret-key-value", key="SECRET_KEY")
    assert is_secret("plain", key="API_TOKEN")
    assert is_secret("plain", key="AUTH_TOKEN")
    assert is_secret("ghp_" + "a" * 36, key="TOKEN")
    assert is_secret("sk_live_" + "b" * 24, key="TOKEN")
    assert is_secret("abcdefgh.ijklmnop.qrstuvwx", key="SESSION")
    assert is_secret("ab" * 16, key="SESSION")
    assert is_secret("line\nbreak", key="NOTES")
    mixed = "aB3xQ9mZ2kLp7wN4rT8vY1cD6h"
    assert len(mixed) >= 24
    assert is_secret(mixed, key="PREFIX")


def test_non_sensitive_short_values_are_kept():
    assert not is_secret("plain", key="APP_NAME")
    assert not is_secret("oauth", key="LOGIN_METHOD")


def test_format_value_quotes_only_when_needed():
    assert format_value("") == ""
    assert format_value("3000") == "3000"
    assert format_value("http://localhost:8000") == "http://localhost:8000"
    assert format_value("hello world") == '"hello world"'
    assert format_value('say "hi"') == '"say \\"hi\\""'
