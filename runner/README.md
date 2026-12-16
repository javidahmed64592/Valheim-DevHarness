# DevHarness Runner

The `devharness` command: starts Valheim on a hidden display with the [DevHarness](https://github.com/javidahmed64592/Valheim-DevHarness) mod, plays it with real key presses, and reports which of your checks passed.

How to install and use it is in the [guide](https://javidahmed64592.github.io/Valheim-DevHarness/).

## Development

Build the mod with `dotnet build -c Release` in the repository, and install the runner from this folder with `uv tool install --editable .`. `devharness` then runs the code here, with the mod you built.

Run these in this folder:

```bash
uv sync --extra dev
uv run ruff format .
uv run ruff check .
uv run ty check .
uv run pytest
```

`docs/` holds the guide, and makes the reference from the docstrings.
