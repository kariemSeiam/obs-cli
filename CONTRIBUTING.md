# Contributing

Thanks for your interest in `obs`!

## Development Setup

```bash
git clone https://github.com/kariemseiam/obs-cli.git
cd obs-cli
pip install -e ".[dev]"
```

## Running Tests

```bash
# Acceptance tests (creates temp vault, runs all commands)
bash tests/acceptance.sh
```

## Code Style

- Python 3.10+ with type hints
- Single-file implementation in `src/obs/cli.py`
- 80-character line length
- `_c()` for all ANSI color output
- `_die()` for fatal errors, `_err()` for non-fatal, `_warn()` for warnings

## Pull Request Process

1. Fork the repo and create a feature branch
2. Make your changes — keep the single-file structure unless there's a strong reason to split
3. Run the acceptance tests
4. Update docs (README, GUIDE, FAQ) if adding/changing commands
5. Submit a PR with a clear description

## Release Process

1. Update `__version__` in `src/obs/__init__.py`
2. Update `CHANGELOG.md`
3. Tag: `git tag v0.x.x && git push --tags`
4. Build: `python -m build`
5. Publish: `twine upload dist/*`

## Questions?

Open an issue or reach out to <kariem@seiam.dev>.
