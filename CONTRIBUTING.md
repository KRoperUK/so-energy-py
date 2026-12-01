# Contributing

## Setup

```bash
uv venv
uv pip install -e ".[dev]"
pre-commit install
```

## Checks (the gate)

```bash
pre-commit run --all-files
mypy
pytest --cov=src/so_energy --cov-report=term-missing
```

CI runs the same, on Python 3.12 and 3.13, and checks the package installs next to
Home Assistant's pinned aiohttp.

## Conventions

- Conventional commit PR titles (`feat:`, `fix:`, `docs:`); they drive release-please.
- No real account data in code, tests, fixtures or PRs.
- Document every endpoint in `docs/api-reference.md` with its evidence.
