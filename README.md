# envsync

envsync is a command-line tool that scans a project for environment variable names and writes them to `.env.example`. Values in the example file are empty or obvious non-secret placeholders.

Real secret values are never written. Names are read from source code and, when present, from `.env`. Values in `.env` are ignored.

## Install

Python 3.10 or newer.

```bash
pip install -e .
```

That installs the `envsync` command. For tests, install the development extra:

```bash
pip install -e ".[dev]"
pytest
```

`python -m envsync` runs the same command when the script directory is not on `PATH`.

## Usage

```text
envsync [ROOT] [-o OUTPUT] [--env FILE | --no-env] [--check]
```

`ROOT` is the directory to scan. It defaults to the current directory. The example file is written to `ROOT/.env.example` unless `-o` / `--output` sets another path.

When `ROOT/.env` exists, envsync reads it for additional names. `--env` selects a different file. `--no-env` skips that file. Only names are read from `.env`.

```bash
envsync examples/sample-app
envsync examples/sample-app --check
```

The first command writes or updates `examples/sample-app/.env.example`. The second does not write. It exits 0 when every name found in the sample source or in the sample `.env` is already present, and exits 1 when a name is missing or an example value looks like a secret.

Exit codes:

| Code | Meaning |
| --- | --- |
| 0 | The example file was written, or `--check` found nothing to fix. |
| 1 | `--check` failed. |
| 2 | The scan root, an explicit `--env` file, or the output path could not be used. |

If `.env.example` already exists, envsync keeps its comments, blank lines, key order, and values that do not look like secrets. Names that are new are appended in sorted order. A value that looks like a secret is cleared on write. Names that appear only in `.env.example` are left in place. Running the command again does not rearrange a file it has already written.

`--check` is meant for CI. It prints missing names, and the names of example entries whose values look like secrets. It does not print values from `.env`.

## Supported patterns

Dynamic names such as `os.environ[variable]` and `process.env[name]` are not discovered.

### Python (`.py`)

Files are parsed with the Python AST. If a file has a syntax error, envsync falls back to a text search for the same call shapes. That fallback can also match comments.

- `os.environ["NAME"]` and `os.environ['NAME']`
- `os.environ.get("NAME")` and `os.environ.get("NAME", default)`
- `os.getenv("NAME")` and `os.getenv("NAME", default)`
- `environ["NAME"]` and `environ.get("NAME", default)`
- `getenv("NAME")` and `getenv("NAME", default)`
- the same calls with `key=` and `default=`

A literal `default` is copied only when it is a string, number, or boolean and it does not look like a secret. Boolean defaults are written as `true` or `false`. `None` leaves the example value empty.

### JavaScript and TypeScript

Scanned extensions: `.js`, `.jsx`, `.mjs`, `.cjs`, `.ts`, `.tsx`, `.mts`, `.cts`.

The scanner is lexical. It skips line comments, block comments, and quoted strings, and it scans `${...}` interpolations inside template literals. It is not a full JavaScript parser, so a match inside a regex literal or a JSX text node can be reported.

- `process.env.NAME` and `process.env?.NAME`
- `process.env["NAME"]` and `process.env['NAME']`
- `process.env?.["NAME"]` and `process.env?.['NAME']`
- `import.meta.env.NAME` and `import.meta.env?.NAME`
- `import.meta.env["NAME"]` and `import.meta.env['NAME']`
- `import.meta.env?.["NAME"]` and `import.meta.env?.['NAME']`
- a string, number, `true`, or `false` after `||` or `??`

## Placeholders

A literal default from source is written when it looks safe, for example `3000`, `false`, `info`, `development`, or `http://localhost:8000`. The example value is left empty when the literal looks like a secret:

- a known token prefix such as `ghp_`, `sk_live_`, or `AKIA`
- a URL with userinfo (`scheme://user:password@host`)
- a JWT-shaped string or a hex string of 32 or more characters
- a long high-entropy token
- any non-placeholder value whose name contains `SECRET`, `PASSWORD`, `TOKEN`, `API_KEY`, `ACCESS_KEY`, `PRIVATE_KEY`, `CREDENTIAL`, or `AUTH` as its own word

Obvious placeholders such as `changeme`, `your-token`, `true`, `false`, `localhost`, and `development` are kept even on those names. `AUTHOR` is not treated as `AUTH`.

Values from `.env` are never written, including values that would have been safe placeholders.

## Directories that are skipped

`node_modules`, `.git`, `venv`, `.venv`, `__pycache__`, `dist`, `build`, `.tox`, `.mypy_cache`, `.pytest_cache`, `.ruff_cache`, `.next`, `coverage`, `htmlcov`, `site-packages`, and any directory whose name ends with `.egg-info`.

Files larger than 1 MiB, files that contain a null byte, and files that are not valid UTF-8 are skipped.

## Example

[`examples/sample-app`](examples/sample-app) is a small Python and TypeScript tree. Its `.env` file holds fake values so the tool has something it must not copy. Those values are not real credentials.

```bash
envsync examples/sample-app
envsync examples/sample-app --check
```

The checked-in `.env.example` includes `PORT=3000` from the code default, not the `PORT` value stored in `.env`. `API_TOKEN`, `CACHE_URL`, `DATABASE_URL`, `SECRET_KEY`, and `HARDCODED_TOKEN` are present with empty values. `CACHE_URL` is empty even though the fake `.env` value is only a local Redis URL, because values from `.env` are never copied.

## Security

envsync keeps an example env file aligned with the names a project reads. It is not a secret scanner for a whole repository.

- It never copies values from `.env`, and it never prints those values.
- It will still write a literal that appears in source when that literal does not look like a secret. Do not put real secrets in source code.
- `--check` fails when `.env.example` is missing a discovered name or already contains a value that looks like a secret. A later write clears secret-like example values to empty.
- Review `.env.example` before committing it.

## Development

```bash
pip install -e ".[dev]"
pytest
```

GitHub Actions runs that install and `pytest` on Python 3.10, 3.12, and 3.13 for pushes and pull requests to `main`.

## License

[MIT](LICENSE). Copyright (c) 2026 frozen813.
