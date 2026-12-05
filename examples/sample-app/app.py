"""Sample application scanned by envsync.

The strings in this file are placeholders. The fake secrets live in ``.env``
and must not be copied into ``.env.example``.
"""

import os
from os import environ, getenv


def settings() -> dict[str, str]:
    database_url = os.environ["DATABASE_URL"]
    secret_key = os.environ.get("SECRET_KEY")
    port = os.getenv("PORT", "3000")
    debug = os.getenv("DEBUG", "false")
    log_level = os.environ.get("LOG_LEVEL", "info")
    app_name = environ.get("APP_NAME", "sample")
    workers = getenv("WEB_CONCURRENCY", "1")
    # This default looks like a secret, so the example value stays empty.
    hardcoded = os.getenv("HARDCODED_TOKEN", "not-a-real-token-value-1234567890")
    # os.getenv("FROM_PY_COMMENT")
    note = "os.environ['FROM_PY_STRING']"
    return {
        "database_url": database_url,
        "secret_key": secret_key or "",
        "port": port,
        "debug": debug,
        "log_level": log_level,
        "app_name": app_name,
        "workers": workers,
        "hardcoded": hardcoded,
        "note": note,
    }
