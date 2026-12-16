"""Tests for measuring the scenes of a file, with a stand-in for the game."""

import json
from pathlib import Path
from types import ModuleType

import pytest
from conftest import running

from valheim_devharness import scenes
from valheim_devharness.client import Client
from valheim_devharness.game import CheckFailed, Game
from valheim_devharness.measuring import Measured
from valheim_devharness.places import HarnessError


class FakeGame(Game):
    """Stands in for the game: notes what it's asked to measure, and has a log."""

    def __init__(self, name: str = "Harness", typical: float = 4) -> None:
        """Start with an empty log."""
        super().__init__(running(name=name), Client.__new__(Client))
        self.typical = typical
        self.entries: list[dict[str, str]] = []

    def measure(self, seconds: float = 5) -> Measured:
        """Say how long it was measured for."""
        self.entries.append({"level": "Error", "source": "Pets", "text": "lost a leg"})
        return Measured(int(seconds), 250, self.typical, 8, 12, 1, 0)

    def log(self, *_: str) -> list[dict[str, str]]:
        """Return the log."""
        return list(self.entries)


def module_with(**functions: object) -> ModuleType:
    """Make a file of scenes."""
    module = ModuleType("everyday")
    vars(module).update(functions)
    return module


def test_every_scene_is_measured_when_its_there(capsys: pytest.CaptureFixture[str]) -> None:
    """It's brought about after before_each, and may say whose game to measure. Errors are pointed out."""
    ran: list[str] = []

    def scene_idle(_: Game) -> None:
        """Doing nothing."""
        ran.append("idle")

    def scene_busy_server(_: Game, server: Game) -> Game:
        ran.append("server")
        return server

    module = module_with(before_each=lambda _: ran.append("before"), scene_idle=scene_idle, scene_b=scene_busy_server)
    games: dict[str, Game] = {"Server": FakeGame("Server", 2), "Harness": FakeGame()}
    rounds: scenes.Rounds = {}
    for _ in range(2):
        scenes.measure(module, scenes.scenes_in(module, []), games, 3, rounds)

    assert ran == ["before", "idle", "before", "server"] * 2
    assert {title: [measured.typical for measured in several] for title, several in rounds.items()} == {
        "Doing nothing.": [4, 4],
        "busy server": [2, 2],
    }
    assert "busy server: something logged an error, which takes time too: Server, Pets: lost a leg" in (
        capsys.readouterr().out
    )


def test_a_scene_that_fails_says_which() -> None:
    """There's nothing to measure then."""

    def scene_riding(_: Game) -> None:
        message = "Waited 5 s for a saddle."
        raise CheckFailed(message)

    module = module_with(scene_riding=scene_riding)
    with pytest.raises(HarnessError, match="riding: Waited 5 s for a saddle"):
        scenes.measure(module, scenes.scenes_in(module, []), {"Harness": FakeGame()}, 1, {})
    with pytest.raises(HarnessError, match="No scene is called far"):
        scenes.scenes_in(module, ["far"])


def test_reports_have_every_scene(tmp_path: Path) -> None:
    """As text with the rounds put together, and as JSON with each of them."""
    fast, slow = (FakeGame(typical=typical).measure() for typical in (4, 5))
    file = tmp_path / "some" / "measured.json"

    text = scenes.report({"Idle": [fast], "Busy": [slow]})
    assert [line for line in text.splitlines() if line and not line.startswith(" ")] == ["Idle", "Busy"]
    assert "4.00 -> 5.00 ms typically" in scenes.report({"Idle": [slow]}, {"Idle": [fast]})

    scenes.write_report(file, {"Idle": [slow, slow]}, {"Idle": [fast]})
    written = json.loads(file.read_text())
    assert [measured["typical"] for measured in written["now"]["Idle"]] == [5, 5]
    assert written["before"]["Idle"][0]["typical"] == 4
    scenes.write_report(file, {"Idle": [slow]})
    assert list(json.loads(file.read_text())) == ["now"]
