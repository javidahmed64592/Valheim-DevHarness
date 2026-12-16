import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from devharness import checks
from devharness.client import CommandError
from devharness.game import CheckFailed, beside, plain, read_log
from devharness.places import HarnessError


class FakeGame:
    """Stands in for the game: keeps a log and takes pictures."""

    def __init__(self) -> None:
        self.entries: list[dict[str, str]] = []

    def log(self, *_: str) -> list[dict[str, str]]:
        return list(self.entries)

    def screenshot(self, target: Path) -> Path:
        return target


def run(game: FakeGame, output: Path, **functions: Any) -> list[checks.Result]:
    module: Any = SimpleNamespace(__file__="checks.py", **functions)
    return checks.run(module, checks.checks_in(module, []), game, output)  # type: ignore[arg-type]


def test_checks_run_in_order_after_before_each(tmp_path: Path) -> None:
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
    def check_bad(_: object) -> None:
        raise error

    bad, good = run(FakeGame(), tmp_path, check_bad=check_bad, check_good=lambda _: None)

    assert not bad.passed
    assert "no meat" in (bad.problem or "")
    assert bad.screenshot == str(tmp_path / "bad.png")
    assert good.passed


def test_a_check_fails_when_a_mod_logs_an_error_meanwhile(tmp_path: Path) -> None:
    game = FakeGame()
    game.entries.append({"level": "Error", "source": "Old", "text": "before"})

    def check_noisy(_: object) -> None:
        game.entries.append({"level": "Error", "source": "Pets", "text": "lost a leg"})

    noisy, quiet = run(game, tmp_path, check_noisy=check_noisy, check_quiet=lambda _: None)

    assert noisy.errors == ["Pets: lost a leg"]
    assert not noisy.passed
    assert quiet.passed


def test_the_game_closing_stops_the_checks(tmp_path: Path) -> None:
    def check_crash(_: object) -> None:
        raise ConnectionError("The game closed the connection.")

    with pytest.raises(ConnectionError):
        run(FakeGame(), tmp_path, check_crash=check_crash)


def test_a_file_is_loaded_and_its_checks_chosen_by_name(tmp_path: Path) -> None:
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
    results = run(FakeGame(), tmp_path, check_good=lambda _: None)
    checks.write_report(results, {"game": "1.0", "mods": {"me.pets": "Pets 0.2.0"}}, tmp_path / "report.json")

    report = json.loads((tmp_path / "report.json").read_text())
    assert (report["mods"], report["checks"][0]["passed"]) == ({"me.pets": "Pets 0.2.0"}, True)


def test_log_entries_keep_their_stack_traces() -> None:
    log = "[Info   :   BepInEx] Loading\n[Error  : Unity Log] Oops\nStack trace:\n  at Pet\n[Warning:Pets] Hm"

    assert [(entry["level"], entry["source"], entry["text"]) for entry in read_log(log)] == [
        ("Info", "BepInEx", "Loading"),
        ("Error", "Unity Log", "Oops\nStack trace:\n  at Pet"),
        ("Warning", "Pets", "Hm"),
    ]


def test_standing_beside_keeps_the_side_and_the_distance() -> None:
    assert beside([0, 5, 0], [10, 7, 0], 2) == [8, 7, 0]
    assert beside([3, 5, 3], [3, 7, 3], 2) == [3, 7, 1]


def test_colours_are_left_out_of_texts() -> None:
    assert plain("<color=yellow><b>E</b></color> Pet ") == "E Pet"
