"""Command-line interface for envsync."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from envsync import __version__
from envsync.sync import SyncResult, UserError, sync_directory, write_example


def main(argv: list[str] | None = None) -> None:
    """Parse arguments, run a sync or a check, and exit with a status code."""
    try:
        args = parse_args(argv)
        code = execute(args)
    except UserError as exc:
        print(f"envsync: {exc}", file=sys.stderr)
        code = 2
    raise SystemExit(code)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Build the argument parser and parse ``argv``."""
    parser = argparse.ArgumentParser(
        prog="envsync",
        description=(
            "Generate or update a .env.example file from source code and dotenv files. "
            "Real secret values are never written."
        ),
        epilog=(
            "examples:\n"
            "  envsync\n"
            "  envsync examples/sample-app\n"
            "  envsync examples/sample-app --check\n"
            "  envsync . -o deploy/.env.example --env deploy/.env\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "root",
        nargs="?",
        default=".",
        help="directory to scan (default: the current directory)",
    )
    parser.add_argument(
        "-o",
        "--output",
        help="path of the .env.example file to write or check (default: ROOT/.env.example)",
    )
    env_group = parser.add_mutually_exclusive_group()
    env_group.add_argument(
        "--env",
        dest="env_file",
        help="path of the .env file to read names from (default: ROOT/.env when that file exists)",
    )
    env_group.add_argument(
        "--no-env",
        action="store_true",
        help="do not read a .env file",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help=(
            "exit 1 when the example file is missing keys or contains secret-like values; "
            "do not write"
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser.parse_args(argv)


def execute(args: argparse.Namespace) -> int:
    """Run the command described by ``args`` and return an exit code."""
    root = Path(args.root)
    output = Path(args.output) if args.output else root / ".env.example"
    env_file = _env_file(args, root)
    result = sync_directory(root, output, env_file)
    if args.check:
        return report_check(output, result)
    write_example(output, result.content)
    print(f"Wrote {output} ({result.key_count} keys)")
    return 0


def report_check(output: Path, result: SyncResult) -> int:
    """Print check results and return 0 or 1. This never writes."""
    if result.missing or result.secret_keys:
        if not output.is_file():
            print(f"envsync: {output} does not exist", file=sys.stderr)
        if result.missing:
            print(f"envsync: {output} is missing keys:", file=sys.stderr)
            for name in result.missing:
                print(f"  {name}", file=sys.stderr)
        if result.secret_keys:
            print(
                f"envsync: {output} contains values that look like secrets:",
                file=sys.stderr,
            )
            for name in result.secret_keys:
                print(f"  {name}", file=sys.stderr)
        return 1
    if not output.is_file():
        print("No environment variables discovered")
        return 0
    print(f"{output} is up to date ({result.key_count} keys)")
    return 0


def _env_file(args: argparse.Namespace, root: Path) -> Path | None:
    if args.no_env:
        return None
    if args.env_file:
        path = Path(args.env_file)
        if not path.is_file():
            raise UserError(f".env file not found: {path}")
        return path
    candidate = root / ".env"
    if candidate.is_file():
        return candidate
    return None
