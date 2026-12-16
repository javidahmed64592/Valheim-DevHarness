"""Tests for running files of checks, with a stand-in for the game."""

import json
from pathlib import Path
from types import ModuleType
from typing import cast

import pytest

from valheim_devharness import checks
from valheim_devharness.client import CommandError
from valheim_devharness.game import CheckFailed, Game
from valheim_devharness.places import HarnessError
from valheim_devharness.session import Plan


class FakeGame:
    """Stands in for the game: keeps a log and takes pictures."""

    def __init__(self) -> None:
        """Start with an empty log."""
        self.entries: list[dict[str, str]] = []

    def log(self, *_: str) -> list[dict[str, str]]:
        """Return the log."""
        return list(self.entries)

    def fail(self) -> None:
        """Log an error."""
        self.entries.append({"level": "Error", "source": "Pets", "text": "lost a leg"})

    def screenshot(self, target: Path) -> Path:
        """Say where the picture would be."""
        return target


def run(game: FakeGame, output: Path, **functions: object) -> list[checks.Result]:
    """Run some functions as if they were a file of checks."""
    module = ModuleType("pets")
    vars(module).update({"__file__": "checks.py", **functions})
    return checks.run(module, checks.checks_in(module, []), {"Harness": cast(Game, game)}, output)


def test_checks_run_in_order_after_before_each(tmp_path: Path) -> None:
    """Only functions named check_ are checks, in the order they're written."""
    ran = []

    def check_first(_: object) -> None:
        ran.append("first")

    def check_second(_: object) -> None:
        """Say what it's about."""
        ran.append("second")

    results = run(
        FakeGame(),
        tmp_path,
        before_each=lambda _: ran.append("before"),
        check_first=check_first,
        check_second=check_second,
        helper=lambda _: ran.append("helper"),
    )

    assert ran == ["before", "first", "before", "second"]
    assert [(result.title, result.passed) for result in results] == [("first", True), ("Say what it's about.", True)]


@pytest.mark.parametrize("error", [CheckFailed("no meat"), CommandError("no meat"), ValueError("no meat")])
def test_a_check_that_raises_fails_with_a_picture_and_the_next_still_runs(tmp_path: Path, error: Exception) -> None:
    """One failure doesn't stop the others."""

    def check_bad(_: object) -> None:
        raise error

    bad, good = run(FakeGame(), tmp_path, check_bad=check_bad, check_good=lambda _: None)

    assert not bad.passed
    assert "no meat" in (bad.problem or "")
    assert bad.screenshots == [str(tmp_path / "bad.png")]
    assert good.passed


def test_a_check_fails_when_a_mod_logs_an_error_meanwhile(tmp_path: Path) -> None:
    """Errors from before the check don't count."""
    game = FakeGame()
    game.entries.append({"level": "Error", "source": "Old", "text": "before"})

    def check_noisy(_: object) -> None:
        game.fail()

    noisy, quiet = run(game, tmp_path, check_noisy=check_noisy, check_quiet=lambda _: None)

    assert noisy.errors == ["Pets: lost a leg"]
    assert not noisy.passed
    assert quiet.passed


def test_the_game_closing_stops_the_checks(tmp_path: Path) -> None:
    """Without a game the others can't run."""

    def check_crash(_: object) -> None:
        msg = "The game closed the connection."
        raise ConnectionError(msg)

    with pytest.raises(ConnectionError):
        run(FakeGame(), tmp_path, check_crash=check_crash)


def test_a_file_is_loaded_and_its_checks_chosen_by_name(tmp_path: Path) -> None:
    """Loading leaves nothing behind in the mod's repository."""
    file = tmp_path / "pets.py"
    file.write_text("MODS = ['Pets']\ndef check_home(game): pass\ndef check_away(game): pass\n")
    module = checks.load(file)

    assert module.MODS == ["Pets"]
    assert [left.name for left in tmp_path.iterdir()] == ["pets.py"]
    assert [check.__name__ for check in checks.checks_in(module, ["away"])] == ["check_away"]
    with pytest.raises(HarnessError, match="No check is called far"):
        checks.checks_in(module, ["far"])
    with pytest.raises(HarnessError, match="isn't a Python file"):
        checks.load(tmp_path / "gone.py")


def test_the_report_names_the_versions(tmp_path: Path) -> None:
    """A report says what it was found with."""
    results = run(FakeGame(), tmp_path, check_good=lambda _: None)
    checks.write_report(
        results, {"Harness": {"game": "1.0", "mods": {"me.pets": "Pets 0.2.0"}}}, tmp_path / "report.json"
    )

    report = json.loads((tmp_path / "report.json").read_text())
    assert report["games"]["Harness"]["mods"] == {"me.pets": "Pets 0.2.0"}
    assert report["checks"][0]["passed"]


def test_a_check_gets_the_players_it_names(tmp_path: Path) -> None:
    """The first player has any name, and the others their own."""
    games = {name: cast(Game, FakeGame()) for name in ("Server", "Harness", "Second", "Third")}
    got: list[tuple] = []

    def check_some(game: object, third: object, server: object) -> None:
        got.append((game, third, server))

    def check_second(second: object) -> None:
        got.append((second,))

    def check_fourth(game: object, fourth: object) -> None:
        got.append((game, fourth))

    checks.call(check_some, games)
    checks.call(check_second, games)
    assert got == [(games["Harness"], games["Third"], games["Server"]), (games["Second"],)]
    with pytest.raises(HarnessError, match="asks for fourth, but there are only Server, Harness"):
        checks.call(check_fourth, games)

    def check_bad(second: FakeGame) -> None:
        second.fail()

    module = ModuleType("pets")
    vars(module).update({"__file__": "checks.py", "check_bad": check_bad})
    (bad,) = checks.run(module, checks.checks_in(module, []), games, tmp_path)
    assert bad.errors == ["Second, Pets: lost a leg"]
    assert [Path(picture).name for picture in bad.screenshots] == ["bad-Harness.png", "bad-Second.png", "bad-Third.png"]


def test_a_file_says_what_to_start() -> None:
    """Without anything it's one player without mods."""
    module = ModuleType("pets")
    assert checks.plan(module) == Plan()

    vars(module).update({"MODS": ["Pets"], "PLAYERS": 2, "SERVER": True, "MODS_OF": {"Server": []}, "WORLD": "Meadow"})
    plan = checks.plan(module)
    assert plan.names() == ["Server", "Harness", "Second"]
    assert (plan.mods_for("Server"), plan.mods_for("Second"), plan.world) == ([], ["Pets"], "Meadow")

    vars(module)["PLAYERS"] = 5
    with pytest.raises(HarnessError, match="1 to 4 players, not 5"):
        checks.plan(module)
