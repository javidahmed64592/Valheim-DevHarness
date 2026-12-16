"""Runs a file of checks in the game and reports which passed.

A check is a function whose name starts with `check_`, taking a `Game`. Its docstring says what it's about. It fails
when it raises, or when a mod logs an error meanwhile. A function called `before_each` runs before every check. `MODS`,
`SETTINGS` and `WORLD` at the top of the file say what to start the game with.
"""

import importlib.util
import json
import re
import sys
import time
import traceback
from dataclasses import asdict, dataclass, field
from pathlib import Path
from types import FunctionType, ModuleType
from typing import Any

from valheim_devharness.client import CommandError
from valheim_devharness.game import CheckFailed, Game
from valheim_devharness.places import HarnessError


@dataclass
class Result:
    """How one check went."""

    name: str
    title: str
    passed: bool
    seconds: float
    problem: str | None = None
    screenshot: str | None = None
    errors: list[str] = field(default_factory=list)


def load(file: Path) -> ModuleType:
    """Run a file of checks, which defines them."""
    spec = importlib.util.spec_from_file_location(file.stem, file)
    if not file.is_file() or spec is None or spec.loader is None:
        msg = f"{file} isn't a Python file."
        raise HarnessError(msg)
    module = importlib.util.module_from_spec(spec)
    # Don't leave a __pycache__ folder in the mod's repo.
    before, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = before
    return module


def checks_in(module: ModuleType, only: list[str]) -> list[FunctionType]:
    """Return a file's checks in the order they're written, or just those with one of some texts in their name."""
    checks = [
        value for name, value in vars(module).items() if name.startswith("check_") and isinstance(value, FunctionType)
    ]
    if only:
        checks = [check for check in checks if any(text in check.__name__ for text in only)]
    if not checks:
        raise HarnessError("There are no checks to run." if not only else f"No check is called {' or '.join(only)}.")
    return checks


def run(module: ModuleType, checks: list[FunctionType], game: Game, output: Path) -> list[Result]:
    """Run checks one after the other, printing how each went. A picture is saved when one fails."""
    results = []
    for check in checks:
        result = _run_one(module, check, game, output)
        results.append(result)
        print(describe(result), flush=True)
    return results


def _run_one(module: ModuleType, check: FunctionType, game: Game, output: Path) -> Result:
    name = check.__name__.removeprefix("check_")
    title = (check.__doc__ or name.replace("_", " ")).strip().splitlines()[0]
    logged = len(game.log("Error", "Fatal"))
    began = time.monotonic()
    problem = None
    try:
        before = getattr(module, "before_each", None)
        if before is not None:
            before(game)
        check(game)
    except (CheckFailed, CommandError) as error:
        problem = f"{error}{_line(error, module)}"
    except (OSError, HarnessError):
        # The game or the display is gone, so the other checks can't run either.
        raise
    except Exception:
        problem = traceback.format_exc()
    seconds = time.monotonic() - began
    errors = [f"{entry['source']}: {entry['text']}" for entry in game.log("Error", "Fatal")[logged:]]
    if problem is None and errors:
        problem = "Something logged an error."
    result = Result(name, title, problem is None, round(seconds, 1), problem, None, errors)
    if problem is not None:
        result.screenshot = str(game.screenshot(output / f"{re.sub(r'[^a-zA-Z0-9_]', '_', name)}.png"))
    return result


def _line(error: BaseException, module: ModuleType) -> str:
    """Say which line of the file of checks an error came from."""
    lines = [frame.lineno for frame in traceback.extract_tb(error.__traceback__) if frame.filename == module.__file__]
    return f" (line {lines[-1]})" if lines else ""


def describe(result: Result) -> str:
    """Return a result as text."""
    lines = [f"{'PASS' if result.passed else 'FAIL'}  {result.title} ({result.seconds:g} s)"]
    if result.problem:
        lines += [f"      {line}" for line in result.problem.splitlines()]
    lines += [f"      log: {line}" for error in result.errors for line in error.splitlines()[:6]]
    if result.screenshot:
        lines.append(f"      picture: {result.screenshot}")
    return "\n".join(lines)


def write_report(results: list[Result], status: dict[str, Any], file: Path) -> None:
    """Save the results with the versions they were found with."""
    report = {"game": status["game"], "mods": status["mods"], "checks": [asdict(result) for result in results]}
    file.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
