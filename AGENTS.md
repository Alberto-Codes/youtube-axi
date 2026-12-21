# Agent instructions

Read README.md, docs/README.md, docs/explanation/design.md, docs/reference/commands.md and docs/explanation/development.md before you change code.

- Implement one usable outcome at a time with the simplest correct solution.
- Follow AXI at the output boundary. Write TOON on stdout, errors included. Write progress on stderr.
- Use exit code 0 for success, 1 when a command cannot complete, and 2 for incorrect usage.
- Reject an unknown flag, and list the valid flags.
- Keep the hexagonal layers. Reach external programs and the network only through adapters.
- Do not add a runtime dependency without a demonstrated need.
- Write the documents in Simplified Technical English. See docs/README.md.

## Gates

Run the local gates before you push.

- Install the hooks: `uv run --locked pre-commit install --hook-type pre-commit --hook-type pre-push`.
- The pre-commit hook runs `scripts/check fast`. The pre-push hook runs `scripts/check`.
- Run `scripts/check` before you deliver. It must exit 0.
- A module has a maximum of 300 code lines. A function has a maximum of 50 code lines. `scripts/check_loc.py` counts the code lines below `src` and does not count comments and docstrings. A module of 301 code lines or a function of 51 code lines fails. Decompose the code when it is too large.
- Never silence a gate. Fix the cause. Do not add a `per-file-ignores` entry, `# noqa` or `# type: ignore` without a stated reason. Do not use `--no-verify` and do not make the scope of a gate smaller.
- Each `per-file-ignores` entry in `pyproject.toml` has a comment that gives its reason.

## Rules for each command change

1. Change `docs/reference/commands.md` before you change behavior.
2. A hint names only a command that operates. The change that adds a command adds its hints to the earlier commands.
3. Put fixtures in `tests/fixtures/<video id>/`. Tests do not contact the network.
4. A test session sends a maximum of 5 live caption requests (`transcript` or `find` for a video that is not in the cache): one at a time, never in parallel, and at least 60 s apart. Stop at the first refusal (HTTP 429). Tests use the recorded fixtures.
5. Run `uv run scripts/generate-skill` and commit `skills/youtube-axi/SKILL.md`. Change the judgment sections in `skill.py` when the command changes how an agent works.
