"""Runs a file of checks in the game and reports which passed.

A check is a function whose name starts with `check_`, taking a `Game`. Its docstring says what it's about. It fails
when it raises, or when a mod logs an error meanwhile. A function called `before_each` runs before every check.

What to start the game with is at the top of the file: `MODS`, `SETTINGS` and `WORLD`. With `PLAYERS = 2` there are two
players in the world, and with `SERVER = True` they're on a dedicated server. `MODS_OF` says which mods a player or the
server has instead, by name, such as `{"Second": [], "Server": []}`. A check gets the first player, and the others by
their names: `def check_chat(game, second, server)`.
"""

import importlib.util
import inspect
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
from valheim_devharness.session import PLAYERS, SERVER, Plan


@dataclass
class Result:
    """How one check went."""

    name: str
    title: str
    passed: bool
    seconds: float
    problem: str | None = None
    screenshots: list[str] = field(default_factory=list)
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
    return functions_in(module, "check", only)


def functions_in(module: ModuleType, kind: str, only: list[str]) -> list[FunctionType]:
    """Return a file's functions of a kind, such as `check`; see `checks_in`."""
    found = [
        value for name, value in vars(module).items() if name.startswith(f"{kind}_") and isinstance(value, FunctionType)
    ]
    if only:
        found = [function for function in found if any(text in function.__name__ for text in only)]
    if not found:
        raise HarnessError(f"There are no {kind}s to run." if not only else f"No {kind} is called {' or '.join(only)}.")
    return found


def title_of(function: FunctionType, kind: str) -> str:
    """Return the first line of what a function says it's about, or its name without its kind."""
    name = function.__name__.removeprefix(f"{kind}_").replace("_", " ")
    return (function.__doc__ or name).strip().splitlines()[0]


def plan(module: ModuleType) -> Plan:
    """Return what a file's checks need to be started with."""
    players = getattr(module, "PLAYERS", 1)
    if not 1 <= players <= len(PLAYERS):
        msg = f"There can be 1 to {len(PLAYERS)} players, not {players}."
        raise HarnessError(msg)
    return Plan(
        mods=list(getattr(module, "MODS", [])),
        mods_of={name: list(mods) for name, mods in getattr(module, "MODS_OF", {}).items()},
        settings=getattr(module, "SETTINGS", {}),
        world=getattr(module, "WORLD", "DevHarness"),
        players=list(PLAYERS[:players]),
        server=bool(getattr(module, "SERVER", False)),
    )


def run(module: ModuleType, checks: list[FunctionType], games: dict[str, Game], output: Path) -> list[Result]:
    """Run checks one after the other, printing how each went. Pictures are saved when one fails."""
    results = []
    for check in checks:
        result = _run_one(module, check, games, output)
        results.append(result)
        print(describe(result), flush=True)
    return results


def call(function: FunctionType, games: dict[str, Game]) -> object:
    """Call a check with the players, and the server, its parameters name. Any other first one is the first player.

    Returns what it returns.
    """
    others = {name.lower(): game for name, game in games.items() if name != PLAYERS[0]}
    wanted = []
    for position, name in enumerate(inspect.signature(function).parameters):
        if name not in others and position > 0:
            msg = f"{function.__name__} asks for {name}, but there are only {', '.join(games)}. Set PLAYERS or SERVER."
            raise HarnessError(msg)
        wanted.append(others.get(name) or games[PLAYERS[0]])
    return function(*wanted)


def prepare(module: ModuleType, games: dict[str, Game]) -> None:
    """Call a file's `before_each`, if it has one."""
    before_each = getattr(module, "before_each", None)
    if before_each is not None:
        call(before_each, games)


def logged_errors(games: dict[str, Game]) -> dict[str, list[dict[str, str]]]:
    """Return the errors in each game's log."""
    return {name: game.log("Error", "Fatal") for name, game in games.items()}


def new_errors(before: dict[str, list[dict[str, str]]], games: dict[str, Game]) -> list[str]:
    """Return the errors logged since `logged_errors` was asked, with who logged them."""
    return [
        f"{f'{player}, ' if len(games) > 1 else ''}{entry['source']}: {entry['text']}"
        for player, logged in logged_errors(games).items()
        for entry in logged[len(before[player]) :]
    ]


def _run_one(module: ModuleType, check: FunctionType, games: dict[str, Game], output: Path) -> Result:
    name = check.__name__.removeprefix("check_")
    title = title_of(check, "check")
    before = logged_errors(games)
    began = time.monotonic()
    problem = None
    try:
        prepare(module, games)
        call(check, games)
    except (CheckFailed, CommandError) as error:
        problem = f"{error}{_line(error, module)}"
    except (OSError, HarnessError):
        # The game or the display is gone, so the other checks can't run either.
        raise
    except Exception:
        problem = traceback.format_exc()
    seconds = time.monotonic() - began
    errors = new_errors(before, games)
    if problem is None and errors:
        problem = "Something logged an error."
    result = Result(name, title, problem is None, round(seconds, 1), problem, [], errors)
    if problem is not None:
        file = re.sub(r"[^a-zA-Z0-9_]", "_", name)
        result.screenshots = [
            str(game.screenshot(output / f"{file}{f'-{player}' if len(games) > 1 else ''}.png"))
            for player, game in games.items()
            if player != SERVER
        ]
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
    lines += [f"      picture: {screenshot}" for screenshot in result.screenshots]
    return "\n".join(lines)


def write_report(results: list[Result], statuses: dict[str, dict[str, Any]], file: Path) -> None:
    """Save the results with the versions they were found with, by game."""
    versions = {name: {"game": status["game"], "mods": status["mods"]} for name, status in statuses.items()}
    report = {"games": versions, "checks": [asdict(result) for result in results]}
    file.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
