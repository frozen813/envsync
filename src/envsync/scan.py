"""Find environment variable names in Python and JavaScript/TypeScript."""

from __future__ import annotations

import ast
import os
import re
from pathlib import Path

from envsync.secrets import is_secret

SKIP_DIR_NAMES = frozenset(
    {
        "node_modules",
        ".git",
        "venv",
        ".venv",
        "__pycache__",
        "dist",
        "build",
        ".tox",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".next",
        "coverage",
        "htmlcov",
        "site-packages",
    }
)

PYTHON_SUFFIXES = frozenset({".py"})
JS_SUFFIXES = frozenset({".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts"})
SOURCE_SUFFIXES = PYTHON_SUFFIXES | JS_SUFFIXES

MAX_SOURCE_BYTES = 1_048_576

_ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*$")
_NO_LITERAL = object()
_FALLBACK_LITERAL = re.compile(
    r"""^\s*,\s*(?P<lit>"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\d+|True|False|None)"""
)

# Used only when a Python file does not parse. Each pattern matches one call
# shape the AST walker understands, including a one-line literal default.
_PY_FALLBACK = (
    re.compile(
        r"""os\.environ\[\s*(?P<q>['"])(?P<name>[A-Za-z_][A-Za-z0-9_]*)(?P=q)\s*\]"""
    ),
    re.compile(
        r"""os\.environ\.get\(\s*(?P<q>['"])(?P<name>[A-Za-z_][A-Za-z0-9_]*)(?P=q)(?P<rest>[^)\n]*)"""
    ),
    re.compile(
        r"""os\.getenv\(\s*(?P<q>['"])(?P<name>[A-Za-z_][A-Za-z0-9_]*)(?P=q)(?P<rest>[^)\n]*)"""
    ),
    re.compile(
        r"""(?<![.\w])environ\[\s*(?P<q>['"])(?P<name>[A-Za-z_][A-Za-z0-9_]*)(?P=q)\s*\]"""
    ),
    re.compile(
        r"""(?<![.\w])environ\.get\(\s*(?P<q>['"])(?P<name>[A-Za-z_][A-Za-z0-9_]*)(?P=q)(?P<rest>[^)\n]*)"""
    ),
    re.compile(
        r"""(?<![.\w])getenv\(\s*(?P<q>['"])(?P<name>[A-Za-z_][A-Za-z0-9_]*)(?P=q)(?P<rest>[^)\n]*)"""
    ),
)


def iter_source_files(root: Path, skip_files: set[Path] | None = None) -> list[Path]:
    """Return source files under ``root`` in a stable order.

    ``skip_files`` holds resolved paths (for example the ``.env`` file and the
    example output) that must not be scanned even if their suffix matches.
    """
    skipped = skip_files or set()
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(
            name
            for name in dirnames
            if name not in SKIP_DIR_NAMES and not name.endswith(".egg-info")
        )
        for name in sorted(filenames):
            path = Path(dirpath) / name
            if path.suffix.lower() not in SOURCE_SUFFIXES:
                continue
            try:
                resolved = path.resolve()
            except OSError:
                continue
            if resolved in skipped:
                continue
            found.append(path)
    return found


def read_source(path: Path, *, max_bytes: int = MAX_SOURCE_BYTES) -> str | None:
    """Read a UTF-8 source file, or return None when it should be skipped."""
    try:
        size = path.stat().st_size
    except OSError:
        return None
    if size > max_bytes:
        return None
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if b"\0" in data:
        return None
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None


def scan_path(path: Path, *, max_bytes: int = MAX_SOURCE_BYTES) -> dict[str, str | None]:
    """Scan one file. The result maps a name to a safe placeholder or None."""
    text = read_source(path, max_bytes=max_bytes)
    if text is None:
        return {}
    suffix = path.suffix.lower()
    if suffix in PYTHON_SUFFIXES:
        return scan_python(text)
    if suffix in JS_SUFFIXES:
        return scan_javascript(text)
    return {}


def scan_tree(root: Path, skip_files: set[Path] | None = None) -> dict[str, str | None]:
    """Scan every supported file under ``root``."""
    found: dict[str, str | None] = {}
    for path in iter_source_files(root, skip_files):
        for name, placeholder in scan_path(path).items():
            _record(found, name, placeholder)
    return found


def scan_python(source: str) -> dict[str, str | None]:
    """Find ``os.environ`` / ``os.getenv`` usage in Python source."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return _scan_python_fallback(source)
    visitor = _PythonEnvVisitor()
    visitor.visit(tree)
    return visitor.found


def scan_javascript(source: str) -> dict[str, str | None]:
    """Find ``process.env`` and ``import.meta.env`` usage.

    The scan is lexical. Line comments, block comments, and quoted strings are
    skipped. Interpolations inside template literals are scanned. A matching
    pattern in JSX text or in a regex literal can be reported, because those
    are not identified without a full parser.
    """
    found: dict[str, str | None] = {}
    stack: list[tuple[str, int]] = [("code", 0)]
    index = 0
    length = len(source)

    while index < length:
        kind, depth = stack[-1]
        char = source[index]
        nxt = source[index + 1] if index + 1 < length else ""

        if kind == "line_comment":
            if char == "\n":
                stack.pop()
            index += 1
            continue

        if kind == "block_comment":
            if char == "*" and nxt == "/":
                stack.pop()
                index += 2
                continue
            index += 1
            continue

        if kind in ("sq", "dq"):
            quote = "'" if kind == "sq" else '"'
            if char == "\\":
                index += 2
                continue
            if char == quote:
                stack.pop()
                index += 1
                continue
            if char == "\n":
                stack.pop()
                continue
            index += 1
            continue

        if kind == "tmpl":
            if char == "\\":
                index += 2
                continue
            if char == "`":
                stack.pop()
                index += 1
                continue
            if char == "$" and nxt == "{":
                stack.append(("interp", 0))
                index += 2
                continue
            index += 1
            continue

        if char == "/" and nxt == "/":
            stack.append(("line_comment", 0))
            index += 2
            continue
        if char == "/" and nxt == "*":
            stack.append(("block_comment", 0))
            index += 2
            continue
        if char == "'":
            stack.append(("sq", 0))
            index += 1
            continue
        if char == '"':
            stack.append(("dq", 0))
            index += 1
            continue
        if char == "`":
            stack.append(("tmpl", 0))
            index += 1
            continue
        if char == "{" and kind == "interp":
            stack[-1] = (kind, depth + 1)
            index += 1
            continue
        if char == "}" and kind == "interp":
            if depth > 0:
                stack[-1] = (kind, depth - 1)
            else:
                stack.pop()
            index += 1
            continue

        matched = False
        for prefix in ("import.meta.env", "process.env"):
            if not source.startswith(prefix, index) or not _left_boundary(source, index):
                continue
            parsed = _parse_js_access(source, index + len(prefix))
            if parsed is None:
                continue
            name, placeholder, new_index = parsed
            _record(found, name, placeholder)
            index = new_index if new_index > index else index + len(prefix)
            matched = True
            break
        if matched:
            continue
        index += 1

    return found


def _record(found: dict[str, str | None], name: str, placeholder: str | None) -> None:
    if _ENV_NAME.fullmatch(name) is None:
        return
    if placeholder is not None and is_secret(placeholder, key=name):
        placeholder = None
    if name not in found:
        found[name] = placeholder
        return
    if not found[name] and placeholder:
        found[name] = placeholder


def _left_boundary(source: str, index: int) -> bool:
    if index == 0:
        return True
    previous = source[index - 1]
    return not (previous.isalnum() or previous in "_$")


def _parse_js_access(
    source: str, index: int
) -> tuple[str, str | None, int] | None:
    """Parse the member access that follows ``process.env`` or ``import.meta.env``."""
    optional = False
    if source.startswith("?.", index):
        optional = True
        index += 2

    name: str | None = None
    end = index
    if index < len(source) and source[index] == "." and not optional:
        name, end = _read_js_ident(source, index + 1)
    elif optional and index < len(source) and source[index] not in ".[":
        name, end = _read_js_ident(source, index)
    elif index < len(source) and source[index] == "[":
        name, end = _read_js_bracket(source, index)

    if not name:
        return None

    placeholder, after = _parse_js_default(source, end)
    return name, placeholder, after


def _read_js_ident(source: str, index: int) -> tuple[str | None, int]:
    match = re.match(r"[A-Za-z_][A-Za-z0-9_]*", source[index:])
    if not match:
        return None, index
    end = index + match.end()
    if end < len(source) and (source[end].isalnum() or source[end] in "_$"):
        return None, index
    return match.group(0), end


def _read_js_bracket(source: str, index: int) -> tuple[str | None, int]:
    cursor = _skip_ws(source, index + 1)
    if cursor >= len(source) or source[cursor] not in "'\"":
        return None, index
    literal, after = _parse_js_string(source, cursor)
    if literal is _NO_LITERAL or not isinstance(literal, str):
        return None, index
    if _ENV_NAME.fullmatch(literal) is None:
        return None, index
    cursor = _skip_ws(source, after)
    if cursor >= len(source) or source[cursor] != "]":
        return None, index
    return literal, cursor + 1


def _parse_js_default(source: str, index: int) -> tuple[str | None, int]:
    cursor = _skip_ws(source, index)
    if not (source.startswith("??", cursor) or source.startswith("||", cursor)):
        return None, index
    cursor = _skip_ws(source, cursor + 2)
    literal, after = _parse_js_literal(source, cursor)
    if literal is _NO_LITERAL:
        return None, index
    if literal is None:
        return None, after
    return literal, after


def _parse_js_literal(source: str, index: int) -> tuple[str | None | object, int]:
    if index >= len(source):
        return _NO_LITERAL, index
    char = source[index]
    if char in "'\"":
        return _parse_js_string(source, index)
    for word, value in (("true", "true"), ("false", "false"), ("null", None)):
        if source.startswith(word, index) and _right_word_boundary(source, index + len(word)):
            return value, index + len(word)
    match = re.match(r"-?\d+(?:\.\d+)?", source[index:])
    if match and _right_word_boundary(source, index + match.end()):
        return match.group(0), index + match.end()
    return _NO_LITERAL, index


def _parse_js_string(source: str, index: int) -> tuple[str | object, int]:
    quote = source[index]
    cursor = index + 1
    characters: list[str] = []
    while cursor < len(source):
        char = source[cursor]
        if char == "\\":
            if cursor + 1 >= len(source):
                return _NO_LITERAL, index
            escaped = source[cursor + 1]
            characters.append(
                {"n": "\n", "r": "\r", "t": "\t", "\\": "\\", "'": "'", '"': '"', "`": "`"}.get(
                    escaped, escaped
                )
            )
            cursor += 2
            continue
        if char == quote:
            return "".join(characters), cursor + 1
        if char == "\n":
            return _NO_LITERAL, index
        characters.append(char)
        cursor += 1
    return _NO_LITERAL, index


def _skip_ws(source: str, index: int) -> int:
    length = len(source)
    while index < length and source[index] in " \t\r\n":
        index += 1
    return index


def _right_word_boundary(source: str, index: int) -> bool:
    if index >= len(source):
        return True
    char = source[index]
    return not (char.isalnum() or char in "_$")


class _PythonEnvVisitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.found: dict[str, str | None] = {}

    def visit_Subscript(self, node: ast.Subscript) -> None:
        name = _subscript_name(node)
        if name:
            _record(self.found, name, None)
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        parsed = _call_env(node)
        if parsed is not None:
            name, default = parsed
            placeholder = None if default is None else _literal_placeholder(default)
            if placeholder is _NO_LITERAL:
                placeholder = None
            _record(self.found, name, placeholder)
        self.generic_visit(node)


def _is_os_environ(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Attribute)
        and node.attr == "environ"
        and isinstance(node.value, ast.Name)
        and node.value.id == "os"
    )


def _subscript_name(node: ast.Subscript) -> str | None:
    base = node.value
    if not (_is_os_environ(base) or (isinstance(base, ast.Name) and base.id == "environ")):
        return None
    if isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
        name = node.slice.value
        if _ENV_NAME.fullmatch(name):
            return name
    return None


def _call_env(node: ast.Call) -> tuple[str, ast.AST | None] | None:
    if not _is_env_call(node.func):
        return None
    key: str | None = None
    default: ast.AST | None = None
    if node.args:
        key = _string_constant(node.args[0])
        if len(node.args) >= 2:
            default = node.args[1]
    for keyword in node.keywords:
        if keyword.arg == "key":
            key = _string_constant(keyword.value)
        elif keyword.arg == "default":
            default = keyword.value
    if key is None or _ENV_NAME.fullmatch(key) is None:
        return None
    return key, default


def _is_env_call(func: ast.AST) -> bool:
    if isinstance(func, ast.Name) and func.id == "getenv":
        return True
    if isinstance(func, ast.Attribute) and func.attr == "getenv":
        return isinstance(func.value, ast.Name) and func.value.id == "os"
    if isinstance(func, ast.Attribute) and func.attr == "get":
        base = func.value
        if isinstance(base, ast.Name) and base.id == "environ":
            return True
        return _is_os_environ(base)
    return False


def _string_constant(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _literal_placeholder(node: ast.AST) -> str | None | object:
    if not isinstance(node, ast.Constant):
        return _NO_LITERAL
    value = node.value
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return value
    if value is None:
        return None
    return _NO_LITERAL


def _scan_python_fallback(source: str) -> dict[str, str | None]:
    found: dict[str, str | None] = {}
    for pattern in _PY_FALLBACK:
        for match in pattern.finditer(source):
            literal = None
            rest = match.groupdict().get("rest")
            if rest:
                literal_match = _FALLBACK_LITERAL.match(rest)
                if literal_match:
                    literal = literal_match.group("lit")
            _record(found, match.group("name"), _decode_fallback_literal(literal))
    return found


def _decode_fallback_literal(literal: str | None) -> str | None:
    if literal is None or literal == "None":
        return None
    if literal == "True":
        return "true"
    if literal == "False":
        return "false"
    if len(literal) >= 2 and literal[0] == literal[-1] and literal[0] in "'\"":
        return literal[1:-1].replace("\\'", "'").replace('\\"', '"')
    return literal
