"""Decide which values are safe to write into ``.env.example``.

Values read from a real ``.env`` file are never passed here. Callers drop
those values before rendering. This module judges literals found in source
code and values that are already present in ``.env.example``.
"""

from __future__ import annotations

import math
import re
from collections import Counter

# A sensitive word must be its own segment. ``AUTHOR`` contains the letters
# AUTH but is not a credential name; ``API_TOKEN`` is.
_SENSITIVE_KEY = re.compile(
    r"(?<![A-Za-z])(?:"
    r"SECRET|PASSWORD|PASSWD|TOKEN|API_?KEY|ACCESS_?KEY|PRIVATE_?KEY|"
    r"CREDENTIAL|AUTH"
    r")(?![A-Za-z])",
    re.IGNORECASE,
)

_EXACT_SAFE = frozenset(
    {
        "changeme",
        "change-me",
        "change_me",
        "replace-me",
        "replace_me",
        "placeholder",
        "todo",
        "xxx",
        "your-api-key",
        "your-secret",
        "your-token",
        "your-password",
        "true",
        "false",
        "yes",
        "no",
        "on",
        "off",
        "null",
        "none",
        "development",
        "dev",
        "production",
        "prod",
        "staging",
        "test",
        "local",
        "localhost",
        "debug",
        "info",
        "warn",
        "warning",
        "error",
        "critical",
        "0",
        "1",
        "us-east-1",
        "us-east-2",
        "us-west-1",
        "us-west-2",
        "eu-west-1",
        "eu-central-1",
    }
)

_OBVIOUS_PLACEHOLDER = re.compile(
    r"^(?:your[-_].{0,40}|<[^>\n]{1,40}>|\$\{[^}\n]{1,40}\}|todo|changeme|xxx+)$",
    re.IGNORECASE,
)

_SECRET_PREFIXES = (
    "sk_live_",
    "sk_test_",
    "rk_live_",
    "rk_test_",
    "sk-",
    "ghp_",
    "gho_",
    "ghu_",
    "ghs_",
    "ghr_",
    "github_pat_",
    "glpat-",
    "xoxb-",
    "xoxa-",
    "xoxp-",
    "xoxr-",
    "xapp-",
    "AKIA",
    "ASIA",
    "AIza",
    "ya29.",
    "-----BEGIN",
)

_JWT = re.compile(r"^[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}$")
_LONG_HEX = re.compile(r"^[0-9a-fA-F]{32,}$")
_URL = re.compile(
    r"^(?:https?|postgres(?:ql)?|mysql|redis|rediss|mongodb(?:\+srv)?|amqp|amqps)://",
    re.IGNORECASE,
)
_NUMBER = re.compile(r"^[+-]?(?:\d+|\d+\.\d+)$")
_UNQUOTED = re.compile(r"[A-Za-z0-9_./:@+-]+")


def is_secret(value: str, *, key: str | None = None) -> bool:
    """Return True when ``value`` must not be written for ``key``.

    Empty values are safe. Obvious placeholders (``changeme``, ``localhost``,
    ``true``, ``http://localhost:...``) are safe. Everything else on a
    sensitive key name is treated as a secret. Known token prefixes, JWTs,
    long hex strings, URLs with embedded userinfo, and long high-entropy
    tokens are secrets on any key.
    """
    if "\n" in value or "\r" in value:
        return True
    stripped = value.strip()
    if stripped == "":
        return False
    if _is_obvious_placeholder(stripped):
        return False
    if any(stripped.startswith(prefix) for prefix in _SECRET_PREFIXES):
        return True
    if _JWT.fullmatch(stripped):
        return True
    if _LONG_HEX.fullmatch(stripped):
        return True
    if _URL.match(stripped):
        return "@" in stripped
    if _NUMBER.fullmatch(stripped):
        return False
    if _high_entropy(stripped):
        return True
    if key is not None and _SENSITIVE_KEY.search(key):
        return True
    return False


def format_value(value: str) -> str:
    """Return the text that should follow ``=`` in an example file."""
    if value == "":
        return ""
    if _UNQUOTED.fullmatch(value):
        return value
    escaped = (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
    )
    return f'"{escaped}"'


def _is_obvious_placeholder(value: str) -> bool:
    if value.lower() in _EXACT_SAFE:
        return True
    return _OBVIOUS_PLACEHOLDER.fullmatch(value) is not None


def _high_entropy(value: str) -> bool:
    """Flag token-shaped strings without flagging ordinary words and URLs.

    Callers check URL shape before this. Sentences (values that contain a
    space) are left alone. Short values are left alone.
    """
    if len(value) < 24 or " " in value:
        return False
    counts = Counter(value)
    length = len(value)
    entropy = -sum((count / length) * math.log2(count / length) for count in counts.values())
    classes = (
        any(char.islower() for char in value)
        + any(char.isupper() for char in value)
        + any(char.isdigit() for char in value)
        + any(not char.isalnum() for char in value)
    )
    return entropy >= 3.6 and classes >= 3
