"""Tests for source scanning."""

from pathlib import Path

from envsync.scan import (
    SKIP_DIR_NAMES,
    iter_source_files,
    scan_javascript,
    scan_path,
    scan_python,
    scan_tree,
)


def test_required_directories_are_skipped():
    for name in ("node_modules", ".git", "venv", "__pycache__", "dist", "build"):
        assert name in SKIP_DIR_NAMES


def test_python_ast_patterns():
    source = '''
import os
from os import environ, getenv

os.environ["DATABASE_URL"]
os.environ.get("SECRET_KEY")
os.environ.get("LOG_LEVEL", "info")
os.getenv("PORT", "3000")
os.getenv("DEBUG", "false")
os.getenv(key="WORKERS", default="2")
environ["APP_ENV"]
environ.get("APP_NAME", "sample")
getenv("WEB_CONCURRENCY", "1")
getenv("HARDCODED_TOKEN", "not-a-real-token-value-1234567890")
# os.getenv("FROM_COMMENT")
note = "os.environ['FROM_STRING']"
os.getenv("COUNT", 4)
os.getenv("ENABLED", True)
os.getenv("MISSING", None)
'''
    found = scan_python(source)
    assert found["DATABASE_URL"] is None
    assert found["SECRET_KEY"] is None
    assert found["LOG_LEVEL"] == "info"
    assert found["PORT"] == "3000"
    assert found["DEBUG"] == "false"
    assert found["WORKERS"] == "2"
    assert found["APP_ENV"] is None
    assert found["APP_NAME"] == "sample"
    assert found["WEB_CONCURRENCY"] == "1"
    assert found["HARDCODED_TOKEN"] is None
    assert found["COUNT"] == "4"
    assert found["ENABLED"] == "true"
    assert found["MISSING"] is None
    assert "FROM_COMMENT" not in found
    assert "FROM_STRING" not in found


def test_python_fallback_on_syntax_error():
    source = 'def broken(\nos.getenv("FROM_BROKEN", "local")\nos.environ["ALSO_BROKEN"]\n'
    found = scan_python(source)
    assert found["FROM_BROKEN"] == "local"
    assert found["ALSO_BROKEN"] is None


def test_javascript_and_typescript_patterns():
    source = """
const region = process.env.AWS_REGION || "us-east-1";
const bucket = process.env["ASSET_BUCKET"];
const flag = process.env['FEATURE_FLAG'] ?? "off";
const mode = import.meta.env.VITE_MODE || "development";
const url = import.meta.env["VITE_API_URL"] ?? "http://localhost:8000";
const extra = import.meta.env['VITE_EXTRA'];
const optional = process.env?.OPTIONAL_NAME;
const optionalBracket = process.env?.["OPTIONAL_BRACKET"];
const metaOptional = import.meta.env?.VITE_OPTIONAL ?? "yes";
const numberDefault = process.env.TIMEOUT || 30;
const falseDefault = process.env.DEBUG ?? false;
// process.env.FROM_COMMENT
const text = "process.env.FROM_STRING";
const blocked = `process.env.FROM_TEMPLATE`;
const interpolated = `prefix ${process.env.FROM_INTERPOLATION}`;
const nested = `outer ${`process.env.FROM_NESTED_TEXT` + process.env.FROM_NESTED}`;
/* process.env.FROM_BLOCK */
const dynamic = process.env[name];
const other = process.env.KEEP || process.env.ALSO_KEEP;
"""
    found = scan_javascript(source)
    assert found["AWS_REGION"] == "us-east-1"
    assert found["ASSET_BUCKET"] is None
    assert found["FEATURE_FLAG"] == "off"
    assert found["VITE_MODE"] == "development"
    assert found["VITE_API_URL"] == "http://localhost:8000"
    assert found["VITE_EXTRA"] is None
    assert found["OPTIONAL_NAME"] is None
    assert found["OPTIONAL_BRACKET"] is None
    assert found["VITE_OPTIONAL"] == "yes"
    assert found["TIMEOUT"] == "30"
    assert found["DEBUG"] == "false"
    assert found["FROM_INTERPOLATION"] is None
    assert found["FROM_NESTED"] is None
    assert found["KEEP"] is None
    assert found["ALSO_KEEP"] is None
    for absent in (
        "FROM_COMMENT",
        "FROM_STRING",
        "FROM_TEMPLATE",
        "FROM_NESTED_TEXT",
        "FROM_BLOCK",
    ):
        assert absent not in found


def test_javascript_ignores_braces_inside_interpolation():
    source = "const value = `${ (function () { return process.env.INSIDE })() }`;"
    found = scan_javascript(source)
    assert "INSIDE" in found


def test_walk_skips_common_directories_and_limits_size(tmp_path: Path):
    (tmp_path / "app.py").write_text('import os\nos.getenv("VISIBLE")\n', encoding="utf-8")
    (tmp_path / "web.ts").write_text('export const a = process.env.FROM_TS;\n', encoding="utf-8")
    (tmp_path / "web.tsx").write_text('export const a = process.env.FROM_TSX;\n', encoding="utf-8")
    hidden = {
        "node_modules/dep.js": 'process.env.HIDDEN_NM',
        "src/node_modules/dep.js": 'process.env.HIDDEN_NESTED',
        ".git/config.py": 'import os\nos.getenv("HIDDEN_GIT")\n',
        "venv/lib.py": 'import os\nos.getenv("HIDDEN_VENV")\n',
        "__pycache__/x.py": 'import os\nos.getenv("HIDDEN_PYC")\n',
        "dist/bundle.js": 'process.env.HIDDEN_DIST',
        "build/out.py": 'import os\nos.getenv("HIDDEN_BUILD")\n',
        "pkg.egg-info/info.py": 'import os\nos.getenv("HIDDEN_EGG")\n',
    }
    for relative, content in hidden.items():
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    (tmp_path / "big.py").write_text('import os\nos.getenv("TOO_BIG")\n', encoding="utf-8")
    (tmp_path / "binary.py").write_bytes(b"import os\nos.getenv('BIN')\n\0")

    found = scan_tree(tmp_path)
    assert set(found) == {"VISIBLE", "FROM_TS", "FROM_TSX", "TOO_BIG"}

    assert scan_path(tmp_path / "big.py", max_bytes=8) == {}
    files = iter_source_files(tmp_path)
    assert all("node_modules" not in path.parts for path in files)
    assert any(path.name == "binary.py" for path in files)
    assert "BIN" not in found
