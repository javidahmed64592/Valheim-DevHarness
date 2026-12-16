# DevHarness Runner

The `devharness` command: starts Valheim on a hidden display with the [DevHarness](https://github.com/javidahmed64592/Valheim-DevHarness) mod, plays it with real key presses, and reports which of your checks passed.

How to use it is in the [repository's README](https://github.com/javidahmed64592/Valheim-DevHarness#using-it).

## Development

Run these in this folder:

```bash
uv sync --extra dev
uv run ruff format .
uv run ruff check .
uv run ty check .
uv run pytest
```

`docs/` holds the Sphinx documentation, with the reference for everything a check can do.
