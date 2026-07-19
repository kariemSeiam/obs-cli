# Contributing

Thanks for your interest in `obs`!

## Development Setup

```bash
git clone https://github.com/kariemseiam/obs-cli.git
cd obs-cli
pip install -e ".[dev,mcp]"
```

## Running Tests

```bash
# Unit + integration suite (preferred — fast, no network, no live vault)
pytest

# End-to-end smoke test (creates a temp vault, exercises every command)
bash tests/acceptance.sh
```

## Code Style

- Python 3.10+ with type hints; the repo targets **zero `pyright` errors**
  (`uv pip install pyright && pyright` in CI).
- Package layout under `src/obs/` — pure, side-effect-free functions in
  `notes.py` / `wikilinks.py` / `config.py`, CLI wiring in `commands.py`, the
  thin argparse entry in `cli.py`, and the MCP adapter in `mcp_server.py`.
  Keep logic out of `cmd_*` handlers so it stays unit-testable.
- 80-character line length where reasonable.
- `_c()` for all ANSI color output; `_die()` for fatal errors, `_err()` for
  non-fatal, `_warn()` for warnings.

## Pull Request Process

1. Fork the repo and create a feature branch
2. Make your changes — add/adjust tests for any behavior change
3. Run `pytest` and `bash tests/acceptance.sh`
4. Update docs (README, GUIDE, FAQ) if adding/changing commands
5. Submit a PR with a clear description

## Release Process

1. Align `__version__` in `src/obs/__init__.py` with `version` in `pyproject.toml`
2. Update `CHANGELOG.md`
3. Tag: `git tag v0.x.x && git push --tags`
4. Build: `python -m build`
5. Publish: `twine upload dist/*`

## Questions?

Open an issue or reach out to <kariem@seiam.dev>.
