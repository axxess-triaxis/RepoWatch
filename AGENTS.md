# AGENTS.md

Guidance for AI coding agents (Claude Code, Codex, Copilot, Cursor and others) working in this repository.

## Purpose

RepoWatch audits an organisation's repositories for the failure modes AI-assisted teams actually hit (IBM Bob 2.0 hackathon entry). Its checks continue in PORT4LLEO's governance audits and in the RepoWatch GitHub App (`repowatch-app`).

## Repository map

- `src/repowatch/`: the checks and gate logic
- `bin/`, `commands/`: CLI and command definitions
- `.claude-plugin/`: Claude Code plugin manifest
- `tests/`: `test_checks.py`, `test_gate.py`
- `docs/`: findings, prompts, slides, submission
- `bob_sessions/`: recorded hackathon sessions

## Commands

```bash
pip install -r requirements-dev.txt
PYTHONPATH=src python -m pytest -q   # the package lives under src/, as in CI
```

## CI

`ci.yml` runs `python -m pytest -q` on all pull requests and on pushes to `main`. `codeql.yml` runs CodeQL on pull requests and pushes to `main`, weekly, and on demand.

## Rules

- A check reports evidence (file, line, API response) for every finding; never flag without it.
- Keep check behaviour in sync with `repowatch-app` and PORT4LLEO when you change a check's meaning.
- `requirements-dev.txt` is compiled from `requirements-dev.in`.
- Never commit secrets, tokens or `.env` files; document new variables by name only.
- Keep changes small and focused; match the style of the surrounding code.

## Further reading

- `docs/FINDINGS.md` and `docs/findings/`
