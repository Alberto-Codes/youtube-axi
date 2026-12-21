# Development

This document gives the toolchain, the gates, the architecture and the rules for each command change.

## Toolchain

The project supports Python 3.12 and later, and uses `uv`. `uv.lock` locks all tools.
`uv` supplies Python. `requires-python` in `pyproject.toml` gives the supported versions.
`.python-version` gives the version of the development environment. It is 3.12, the oldest supported version, so the gates find a construct that needs a later Python.
`scripts/install` installs the tool on Python 3.14.
The runtime code uses only the standard library. Do not add a runtime dependency without a demonstrated need.
The version is in two places: `version` in `pyproject.toml`, and the constant `VERSION` in `src/youtube_axi/_version.py`. Change both together.
The build backend `uv_build` cannot read a version from a module, so a test in `tests/test_cli.py` makes sure that the two are the same.
The constant keeps `importlib.metadata` out of the `--version` path. `_version.py` imports nothing.

The development group contains `ruff`, `ty`, `pytest`, `pytest-cov`, `docvet`, `import-linter`, `yamllint` and `pre-commit`.

### Supported Python versions

The tool supports Python 3.12 and later.
Python 3.11 is not supported because the code uses a `type` statement.
The gates run on Python 3.12, the oldest supported version.

## Gates

Run the local gates before you push.

| Command | Checks |
|---|---|
| `scripts/check fast` | `uv lock --check`, `scripts/generate-skill --check`, `scripts/check-docs`, `ruff check`, `ruff format --check`, `scripts/check_loc.py src`, `ty check`, `docvet check --all`, `lint-imports`, `yamllint` |
| `scripts/check` | The fast checks, `pytest` with branch coverage (minimum 90 %), and `uv build --no-sources` |

Install the hooks once in each clone or worktree:

```bash
uv run --locked pre-commit install --hook-type pre-commit --hook-type pre-push
```

The pre-commit hook runs `scripts/check fast`. The pre-push hook runs `scripts/check`.
Run `scripts/check` before you open a pull request.

### Rules and limits

The `ruff` rules are in `pyproject.toml`. The line length is 88. The maximum complexity of a function is 12, and a function has a maximum of 7 arguments. The docstrings use the Google convention.

`scripts/check_loc.py` counts the code lines below `src`. It does not count comments and docstrings.

- A module has a maximum of 300 code lines. A module of 301 code lines fails.
- A function has a maximum of 50 code lines in its body. A function of 51 code lines fails. A nested function counts in its parent function and also alone.

When a module or a function is too large, decompose it. Do not change a limit to make a file pass.

Never silence a gate. Fix the cause. Do not add a `per-file-ignores` entry, `# noqa` or `# type: ignore` without a stated reason. Do not use `--no-verify`, and do not make the scope of a gate smaller. Each entry in `per-file-ignores` must have a comment that gives its reason. The `per-file-ignores` in `pyproject.toml` are these:

| Files | Rules | Reason |
|---|---|---|
| `tests/**/*.py` | `S101`, `D100` to `D104`, `PLR2004` | Tests use `assert` and literal values, and test functions do not need docstrings. |
| `tests/test_cli.py`, `tests/test_hooks.py`, `tests/test_install.py`, `tests/test_skill.py` | `S603` | The test runs a program with a list of arguments and no shell. |
| `src/youtube_axi/entry.py` | `PLC0415` | The lazy import keeps the `--version` fast path. |
| `src/youtube_axi/entry.py` | `S603` | Python starts again in UTF-8 mode with an argument list and no shell. |
| `src/youtube_axi/adapters/programs.py` | `S603` | It runs a program from `PATH` with a list of arguments and no shell. |
| `src/youtube_axi/adapters/downloader.py` | `S310` | The scheme is checked before the call. The rule cannot see the check. |
| `scripts/record_fixtures.py` | `S603`, `S310` | It runs `yt-dlp` with a list of arguments and no shell. The scheme is checked before the call. |

## Architecture

The package uses a hexagonal architecture. Each layer imports only the layers below it.

| Layer | Content |
|---|---|
| `skill` | The generator of `skills/youtube-axi/SKILL.md`. It reads the guidance of `cli`. Nothing imports it. |
| `cli` | The composition root. It validates the arguments, connects the adapters to the ports, and renders the output. |
| `adapters` | The implementations of the ports, and `adapters/toon.py`, the only TOON encoder. |
| `application` | The use cases. A use case receives its ports as arguments and does not print. |
| `ports` | The protocols for the external programs, the network and the cache. |
| `domain` | Rules without input or output, for example `Failure`, the error with exit code 1. |

`entry.py` is the console entry point. It answers `-v`, `-V` and `--version` before it imports `cli`.

External programs and the network are reachable only through adapters.
`import-linter` enforces two contracts:

- A `layers` contract keeps the order `skill`, `cli`, `adapters`, `application`, `ports`, `domain`.
- A `forbidden` contract keeps input and output modules, for example `os`, `pathlib`, `subprocess` and `urllib`, out of `domain`.

## Output

- All command output goes to stdout as TOON. Errors also go to stdout.
- Progress and diagnostics go to stderr.
- Exit code 0 is success. Exit code 1 is a `Failure`. Exit code 2 is incorrect usage.
- An unknown flag is a usage error. The error lists the valid flags of the command.
- Tests decode all output with the test-only decoder in `tests/toon_decoder.py`.

## Rules for each command change

1. Change `docs/reference/commands.md` before you change behavior.
2. A hint names only a command that operates. The change that adds a command adds its hints to the earlier commands.
3. Put fixtures in `tests/fixtures/<video id>/`. Tests do not contact the network.
4. A test session sends a maximum of 5 live caption requests: one at a time, never in parallel, and at least 60 s apart. A caption request is a `transcript` or a `find` for a video that is not in the cache. Stop at the first refusal (HTTP 429), and do not use `--retry` on the same network. Tests use the recorded fixtures. YouTube limits caption requests for the host, and all agents and sessions on the host share the limit.
5. Run `uv run scripts/generate-skill` and commit `skills/youtube-axi/SKILL.md`. Change the judgment sections in `skill.py` when the command changes how an agent works.

Each command adds an entry to `COMMANDS` in `cli/commands.py`. The entry gives the usage, the description, the flags and 2 or 3 examples.
`scripts/check-docs` compares the names of `COMMANDS` with the docs. It fails when a command of the tool has no row in the command list of `docs/reference/commands.md`, when a row names a command that the tool does not have, or when a `commands[<n>]` line of the docs does not list the commands of the tool.
The packages `cli`, `application` and `domain` have one module for each command or concern, for example `cli/find.py`, `application/transcript.py` and `domain/find.py`.
