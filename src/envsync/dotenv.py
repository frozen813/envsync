"""Parse and render dotenv lines.

The parser reads names and, for an example file, the values already stored
there. A separate helper returns only names so ``.env`` values can be
discarded by the caller immediately.
"""

from __future__ import annotations

from dataclasses import dataclass
import re

from envsync.secrets import format_value

_ASSIGNMENT = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$")
_BARE_KEY = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)$")
_INLINE_COMMENT = re.compile(r"\s#")


@dataclass(frozen=True)
class DotenvLine:
    """One physical line of a dotenv file."""

    kind: str
    raw: str
    name: str | None = None
    value: str | None = None
    export: bool = False


def parse_dotenv(text: str) -> list[DotenvLine]:
    """Parse ``text`` into lines. Line terminators are not part of ``raw``."""
    return [parse_dotenv_line(line) for line in text.splitlines()]


def parse_dotenv_line(line: str) -> DotenvLine:
    """Parse a single line without its terminator."""
    if line.strip() == "":
        return DotenvLine("blank", line)
    stripped = line.lstrip()
    if stripped.startswith("#"):
        return DotenvLine("comment", line)

    export = False
    body = stripped
    if body.startswith("export ") or body.startswith("export\t"):
        export = True
        body = body[6:].lstrip()

    assignment = _ASSIGNMENT.match(body)
    if assignment:
        name = assignment.group(1)
        value = parse_value(assignment.group(2))
        return DotenvLine("key", line, name=name, value=value, export=export)

    bare = _BARE_KEY.match(body.strip())
    if bare:
        return DotenvLine("key", line, name=bare.group(1), value="", export=export)
    return DotenvLine("other", line)


def parse_value(raw: str) -> str:
    """Return the decoded value from the text after ``=``."""
    if raw.startswith('"'):
        return _parse_double_quoted(raw[1:])
    if raw.startswith("'"):
        return _parse_single_quoted(raw[1:])
    comment = _INLINE_COMMENT.search(raw)
    if comment:
        raw = raw[: comment.start()]
    return raw.rstrip()


def read_env_names(text: str) -> list[str]:
    """Return unique key names in file order. Values are not returned."""
    names: list[str] = []
    seen: set[str] = set()
    for line in parse_dotenv(text):
        if line.kind == "key" and line.name and line.name not in seen:
            seen.add(line.name)
            names.append(line.name)
    return names


def render_assignment(name: str, value: str, *, export: bool = False) -> str:
    """Render a key line. ``value`` must already be a non-secret placeholder."""
    prefix = "export " if export else ""
    return f"{prefix}{name}={format_value(value)}"


def _parse_double_quoted(raw: str) -> str:
    characters: list[str] = []
    index = 0
    while index < len(raw):
        char = raw[index]
        if char == "\\":
            if index + 1 >= len(raw):
                break
            escaped = raw[index + 1]
            characters.append(
                {
                    "n": "\n",
                    "r": "\r",
                    "t": "\t",
                    '"': '"',
                    "\\": "\\",
                }.get(escaped, escaped)
            )
            index += 2
            continue
        if char == '"':
            break
        characters.append(char)
        index += 1
    return "".join(characters)


def _parse_single_quoted(raw: str) -> str:
    end = raw.find("'")
    if end == -1:
        return raw
    return raw[:end]
