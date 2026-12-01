# so-energy-py

> **Unofficial.** Not affiliated with or endorsed by So Energy. The API is
> reverse-engineered from the So Energy app and may change without notice.

Async Python client for the So Energy customer API, written for the
[So Energy Home Assistant integration](https://github.com/KRoperUK/so-energy-hass).

**Status: pre-alpha.** Only the exception hierarchy exists so far; the endpoints are
still being worked out (`docs/api-reference.md`).

## Install

```bash
pip install so-energy
```

(Not on PyPI yet.)

## Development

```bash
uv venv
uv pip install -e ".[dev]"
pre-commit install
pre-commit run --all-files
pytest --cov=src/so_energy
```

## License

MIT
