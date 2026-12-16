"""Tests for playing the game, with a stand-in that answers like the mod."""

import time
from collections.abc import Callable
from typing import Any

import pytest
from conftest import Serve, running

from valheim_devharness.client import CommandError
from valheim_devharness.game import CheckFailed, Game, beside, plain, read_log
from valheim_devharness.places import HarnessError, Places

BOAR = {"id": "1:2", "prefab": "Boar", "name": "Boar", "position": [10, 0, 0], "distance": 10.0}


class World:
    """What the stand-in answers, and what it was asked."""

    def __init__(self) -> None:
        """Start with a boar ten metres away."""
        self.asked: list[tuple[str, dict]] = []
        self.answers: dict[str, Any] = {
            "state": {"position": [0, 0, 0], "lastEvent": 7, "creature": None, "hover": None},
            "find": [BOAR],
            "thing": BOAR,
            "look": 0.2,
        }

    def answer(self, request: dict) -> dict:
        """Answer one command; an answer that's a function is asked each time."""
        self.asked.append((request["command"], request["args"]))
        answer = self.answers.get(request["command"])
        return {"id": request["id"], "ok": True, "result": answer(request["args"]) if callable(answer) else answer}

    def args(self, command: str) -> list[dict]:
        """Return what came with each use of a command."""
        return [args for name, args in self.asked if name == command]


@pytest.fixture
def world() -> World:
    """Make the world the game under test is in."""
    return World()


@pytest.fixture
def game(serve: Serve, world: World, computer: Places) -> Game:
    """Connect to the stand-in."""
    session = running(serve(world.answer), folder=computer.home)
    return Game(session, session.client())


def answers(*several: object) -> Callable[[dict], object]:
    """Give these answers one after the other, and then the last one again and again."""
    left = list(several)
    return lambda _: left.pop(0) if len(left) > 1 else left[0]


def test_things_can_be_asked_about(game: Game, world: World) -> None:
    """Looking around only asks for what's needed."""
    world.answers["read"] = {"level": 2}

    assert game.find("Boar", radius=5) == [BOAR]
    assert game.thing(BOAR) == BOAR
    assert game.exists(BOAR)
    assert not game.exists({**BOAR, "id": "9:9"})
    assert game.saved(BOAR, level="int") == {"level": 2}
    assert game.now() == 7
    assert world.args("find")[0] == {"prefab": "Boar", "radius": 5}
    assert world.args("read") == [{"id": "1:2", "fields": {"level": "int"}}]


def test_the_world_can_be_changed(game: Game, world: World) -> None:
    """Each change names the thing it's about."""
    world.answers |= {"spawn": BOAR, "give": {"prefab": "Club"}, "console": ["Spawned"]}

    assert game.console("spawn Boar") == ["Spawned"]
    assert game.spawn("Boar", tamed=True) == BOAR
    assert game.give("Club", equip=True) == {"prefab": "Club"}
    game.save_on(BOAR, "level", "int", 3)
    game.select("wood_floor")
    game.move([1, 2, 3])
    game.remove(BOAR)

    assert world.args("spawn")[0]["tamed"]
    assert world.args("give") == [{"item": "Club", "count": 1, "quality": 1, "equip": True}]
    assert world.args("write") == [{"id": "1:2", "name": "level", "kind": "int", "value": 3}]
    assert world.args("select") == [{"piece": "wood_floor"}]
    assert world.args("move") == [{"position": [1, 2, 3], "ground": True}]
    assert world.args("remove") == [{"id": "1:2"}]


def test_a_cheat_is_toggled_until_it_is_right(game: Game, world: World) -> None:
    """The console command toggles, so it may take two."""
    world.answers["console"] = answers(["God mode:False"], ["God mode:True"])
    game.cheat("god", on=True)
    assert len(world.args("console")) == 2

    world.answers["console"] = ["Hello"]
    with pytest.raises(HarnessError, match="god doesn't turn off"):
        game.cheat("god", on=False)


def test_events_can_be_chosen_by_kind(game: Game, world: World) -> None:
    """Messages are matched without their colours or capitals."""
    hit, message = {"kind": "hit"}, {"kind": "message", "text": "<color=red>Boar</color> is yours"}
    world.answers["events"] = [hit, message]

    assert game.events(3) == [hit, message]
    assert game.events(3, "hit") == [hit]
    assert game.wait_for_message("boar IS", 3) == "Boar is yours"
    assert world.args("events")[0] == {"since": 3}


def test_waiting_gives_up_in_the_end(game: Game) -> None:
    """The error says what was waited for."""
    assert game.wait_until(lambda: "yes", "an answer") == "yes"
    with pytest.raises(CheckFailed, match=r"Waited 0\.1 s for a boar"):
        game.wait_until(lambda: None, "a boar", timeout=0.1)


def test_expectations_say_what_should_have_been(game: Game) -> None:
    """Anything that counts as true will do."""
    game.expect([1], "there should be one")
    with pytest.raises(CheckFailed, match="there should be one"):
        game.expect([], "there should be one")


def test_the_camera_turns_until_it_is_there(game: Game, world: World) -> None:
    """Turning takes a few goes, and can be to a thing or a position."""
    world.answers["look"] = answers(40, 5, 0.5)
    game.look_at(BOAR)
    assert world.args("look") == [{"id": "1:2"}] * 3

    world.answers["look"] = 90
    with pytest.raises(CheckFailed, match=r"the camera to turn to \[1, 2, 3\]"):
        game.look_at([1, 2, 3], timeout=0.1)


def test_standing_by_a_thing_goes_there_and_looks(game: Game, world: World) -> None:
    """It walks up to a thing that's too far, and stops once the crosshair is on it."""
    world.answers["thing"] = answers(BOAR, {**BOAR, "distance": 1.5})
    nothing = world.answers["state"]
    world.answers["state"] = answers(nothing, nothing, {**nothing, "hover": {"id": "1:2"}})

    game.stand_by(BOAR)

    assert world.args("move") == [{"position": [8.5, 0, 0], "ground": True}]


def test_a_button_is_clicked_once_it_stays_put(game: Game, world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """Hidden buttons don't count, and a window that slides in is waited for."""
    clicks: list[object] = []

    def click(at: tuple[int, int]) -> None:
        clicks.append(at)

    monkeypatch.setattr(game.controls, "click", click)

    def windows(x: int) -> dict:
        craft = {"text": "<b>Craft</b>", "path": "Panel/CraftButton", "usable": True, "onTop": True}
        return {"controls": [{**craft, "at": [0, 0], "onTop": False}, {**craft, "at": [x, 20]}]}

    world.answers["windows"] = answers(windows(1), windows(9), windows(9))
    game.click_on("craft")
    game.click_on("CraftButton")

    assert clicks == [(9, 20), (9, 20)]
    with pytest.raises(CheckFailed, match="a button 'Upgrade' to click"):
        game.click_on("Upgrade", timeout=0.1)


def test_keys_and_pictures_go_to_the_session(game: Game, computer: Places) -> None:
    """They're passed on to the hidden display."""
    began = time.monotonic()
    game.press("H", seconds=0.2)
    assert time.monotonic() - began >= 0.2
    picture = computer.home / "shot.png"
    assert game.screenshot(picture) == picture


def test_the_log_can_be_read_by_level(game: Game, computer: Places) -> None:
    """Without a level it's the whole log."""
    log = computer.home / "BepInEx/LogOutput.log"
    log.parent.mkdir(parents=True)
    log.write_text("[Info   :Pets] Hello\n[Error  :Pets] Oops\n")

    assert [entry["text"] for entry in game.log()] == ["Hello", "Oops"]
    assert [entry["text"] for entry in game.log("Error")] == ["Oops"]


def test_log_entries_keep_their_stack_traces() -> None:
    """Lines without a level belong to the entry above."""
    log = "[Info   :   BepInEx] Loading\n[Error  : Unity Log] Oops\nStack trace:\n  at Pet\n[Warning:Pets] Hm"

    assert [(entry["level"], entry["source"], entry["text"]) for entry in read_log(log)] == [
        ("Info", "BepInEx", "Loading"),
        ("Error", "Unity Log", "Oops\nStack trace:\n  at Pet"),
        ("Warning", "Pets", "Hm"),
    ]


def test_standing_beside_keeps_the_side_and_the_distance() -> None:
    """On the very same spot, any side will do."""
    assert beside([0, 5, 0], [10, 7, 0], 2) == [8, 7, 0]
    assert beside([3, 5, 3], [3, 7, 3], 2) == [3, 7, 1]


def test_colours_are_left_out_of_texts() -> None:
    """What's left is what a player reads."""
    assert plain("<color=yellow><b>E</b></color> Pet ") == "E Pet"


def test_moving_waits_for_the_place_to_load(game: Game, world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """A place can count as not loaded for a moment, but not forever."""
    refused = iter([True, True, False])

    def send(command: str, **args: object) -> None:
        world.asked.append((command, args))
        if next(refused, True):
            msg = "That's too far away to be loaded."
            raise CommandError(msg)

    monkeypatch.setattr(game, "send", send)
    game.move([1, 2, 3])
    assert len(world.args("move")) == 3

    with pytest.raises(CommandError, match="too far away"):
        game.move([1, 2, 3], timeout=0.2)
