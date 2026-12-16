"""Tests for measuring the game, with made-up frames."""

from dataclasses import replace
from typing import Any

import pytest

from valheim_devharness import measuring
from valheim_devharness.measuring import Measured, Method, combine, compare, describe, measure, summarise
from valheim_devharness.places import HarnessError

BITE = {
    "mod": "Better Pets",
    "name": "Pets.Bite.Prefix",
    "role": "prefix",
    "patched": ["Character.Damage"],
    "calls": 20,
    "ms": 5.0,
    "worst": 1.5,
    "allocated": 10000,
}
WALK = {**BITE, "name": "Pets.Walk.Postfix", "role": "postfix", "ms": 1.0, "allocated": 0}


def noted(frames: list[float], *methods: dict[str, Any]) -> dict[str, Any]:
    """Return what the mod notes about some frames."""
    return {"frames": frames, "allocated": 8000, "collections": 1, "methods": list(methods), "untimed": {}}


def took(typical: float, *methods: Method) -> Measured:
    """Return a measurement with a typical frame."""
    return Measured(100, 1000 / typical, typical, typical * 2, typical * 3, 5, 1, list(methods))


def method(name: str, ms: float, mod: str = "Pets") -> Method:
    """Return a method that takes some time of a frame."""
    return Method(mod, name, "update", [], ms, 1, ms * 2, 0)


def test_the_methods_are_timed_apart_from_the_frames(monkeypatch: pytest.MonkeyPatch) -> None:
    """First the frames without the timer, and then the methods with it."""
    slept: list[float] = []
    monkeypatch.setattr(measuring.time, "sleep", slept.append)
    asked: list[object] = []

    def send(command: str, **args: object) -> object:
        asked.append(args.get("methods", command))
        return noted([4.0] * 10, *([BITE] if asked[-2:] == [True, "measured"] else []))

    measured = measure(send, 3)

    assert asked == [False, "measured", True, "measured"]
    assert all(seconds > 3 for seconds in slept)
    assert [method.name for method in measured.methods] == ["Pets.Bite.Prefix"]
    with pytest.raises(HarnessError, match="more than 0 seconds"):
        measure(send, 0)


def test_frames_are_summed_up() -> None:
    """The typical frame isn't moved by a few long ones, but the frames per second are."""
    measured = summarise(noted([4.0] * 98 + [30.0, 8.0]), noted([5.0] * 10))

    assert (measured.frames, measured.typical, measured.slow, measured.worst) == (100, 4.0, 30.0, 30.0)
    assert measured.fps == pytest.approx(1000 / 4.3)
    assert measured.kilobytes == pytest.approx(0.08)


def test_methods_are_per_frame_the_longest_first() -> None:
    """Their frames are those that were noted along with them."""
    measured = summarise(noted([4.0] * 100), noted([5.0] * 10, WALK, BITE))

    bite, walk = measured.methods
    assert (bite.ms, bite.calls, bite.worst, bite.kilobytes) == (0.5, 2, 1.5, 1)
    assert walk.ms == pytest.approx(0.1)
    assert measured.mods() == {"Better Pets": pytest.approx(0.6)}
    assert measured.mod("betterpets") == pytest.approx(0.6)
    assert measured.mod("Hoe") == 0


def test_rounds_are_combined() -> None:
    """A method that ran in one round only counts for half."""
    both = combine([took(4, method("A", 1), method("B", 1)), took(5, method("A", 3))])

    assert (both.frames, both.typical, both.worst, both.collections) == (200, 4.5, 15, 2)
    assert [(method.name, method.ms, method.worst) for method in both.methods] == [("A", 2, 6), ("B", 0.5, 2)]


def test_a_measurement_as_text() -> None:
    """It has the frames, the memory, the mods and their methods."""
    measured = summarise(noted([4.0] * 100), {**noted([5.0] * 10, BITE), "untimed": {"Pets.Odd": "No body"}})
    many = replace(measured.methods[0], patched=["A.A", "B.B", "C.C", "D.D"], kilobytes=0)
    text = describe(replace(measured, methods=[measured.methods[0], many]))

    assert "4.00 ms typically" in text
    assert "(250 FPS)" in text
    assert "500.0 µs  Better Pets: Pets.Bite.Prefix (prefix of Character.Damage), 2.0 calls, 1.0 kB, 1.50 ms" in text
    assert "(prefix of A.A, B.B, C.C and 1 more), 2.0 calls, 1.50 ms" in text
    assert "untimed  Pets.Odd: No body" in text
    assert "methods" not in describe(took(4))


@pytest.mark.parametrize(
    ("before", "now", "verdict"),
    [
        ([4.0, 4.1], [4.5, 4.6], "(+0.50, a clear difference: rounds of the same build differ by up to 0.10)"),
        ([4.0, 4.1], [4.0, 4.4], "(+0.15, no clear difference"),
        ([4.0, 4.1], [4.2, 4.2], "(+0.15, no clear difference"),
        ([4.0, 4.1, 4.0], [4.2, 4.2, 4.2], "(+0.17, a clear difference"),
        ([4.0], [5.0], "(+1.00, one round of each can't tell"),
    ],
)
def test_a_difference_is_held_against_what_rounds_differ_by(
    before: list[float], now: list[float], verdict: str
) -> None:
    """The same build isn't equally fast every time, and with two rounds that's hardly known."""
    assert verdict in compare([took(ms) for ms in before], [took(ms) for ms in now])


def test_methods_are_compared_by_how_much_they_changed() -> None:
    """Also those that are new or gone, but not those that hardly changed."""
    text = compare(
        [took(4, method("Same", 2), method("Gone", 0.5), method("Faster", 1))],
        [took(4, method("Same", 2.0005), method("New", 0.25), method("Faster", 0.2, mod="Pets"))],
    )

    lines = [line.split("Pets: ")[1].split(" ")[0] for line in text.splitlines() if "Pets: " in line]
    assert lines == ["Faster", "Gone", "New"]
    assert " 500.0 µs ->     0.0 µs  Pets: Gone" in text
