"""Measures the scenes of a file: situations in the game, such as standing in a base with the build menu open.

A scene is a function whose name starts with `scene_`, taking a `Game` like a check does and in the same kind of file;
see `checks`. It brings the situation about, and the game is measured when it returns. It may return the `Game` to
measure, such as the server's. Otherwise it's the first player's.
"""

import json
from dataclasses import asdict
from pathlib import Path
from types import FunctionType, ModuleType

from valheim_devharness import checks
from valheim_devharness.game import CheckFailed, Game
from valheim_devharness.measuring import Measured, combine, compare, describe
from valheim_devharness.places import HarnessError
from valheim_devharness.session import PLAYERS

Rounds = dict[str, list[Measured]]
"""What was measured in each scene, by its title, in every round."""


def scenes_in(module: ModuleType, only: list[str]) -> list[FunctionType]:
    """Return a file's scenes in the order they're written, or just those with one of some texts in their name."""
    return checks.functions_in(module, "scene", only)


def measure(
    module: ModuleType, scenes: list[FunctionType], games: dict[str, Game], seconds: float, rounds: Rounds
) -> None:
    """Measure every scene once more, adding to the rounds. Raise HarnessError when one can't be brought about."""
    for scene in scenes:
        title = checks.title_of(scene, "scene")
        before = checks.logged_errors(games)
        try:
            checks.prepare(module, games)
            chosen = checks.call(scene, games)
        except CheckFailed as error:
            msg = f"{title}: {error}"
            raise HarnessError(msg) from error
        game = chosen if isinstance(chosen, Game) else games[PLAYERS[0]]
        rounds.setdefault(title, []).append(game.measure(seconds))
        for error in checks.new_errors(before, games):
            print(f"{title}: something logged an error, which takes time too: {error}", flush=True)


def report(now: Rounds, before: Rounds | None = None) -> str:
    """Return what was measured as text, next to what it was before if given."""
    parts = []
    for title, rounds in now.items():
        text = describe(combine(rounds)) if before is None else compare(before[title], rounds)
        parts.append("\n".join([title, *(f"  {line}" for line in text.splitlines())]))
    return "\n\n".join(parts)


def write_report(file: Path, now: Rounds, before: Rounds | None = None) -> None:
    """Save what was measured in every round."""
    sides = {"now": now} if before is None else {"before": before, "now": now}
    found = {
        side: {title: [asdict(measured) for measured in several] for title, several in rounds.items()}
        for side, rounds in sides.items()
    }
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(found, indent=2) + "\n", encoding="utf-8")
