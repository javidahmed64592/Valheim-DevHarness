"""Tests for the keys and the mouse, with a stand-in for xdotool."""

import os
from pathlib import Path

import pytest

from valheim_devharness.controls import Controls, split_button, split_keys, typing
from valheim_devharness.places import HarnessError


def test_keys_get_the_names_xdotool_knows() -> None:
    """Everyday names become X's, and letters are lower case."""
    assert split_keys("Alt+H") == ["Alt_L", "h"]
    assert split_keys("f") == ["f"]
    assert split_keys("F5") == ["F5"]
    assert split_keys("Ctrl + Shift + Delete") == ["Control_L", "Shift_L", "Delete"]


@pytest.mark.parametrize("wrong", ["", "+", "Alt+"])
def test_a_missing_key_is_refused(wrong: str) -> None:
    """An empty name is an error, rather than a key that does nothing."""
    with pytest.raises(HarnessError, match="isn't a key"):
        split_keys(wrong)


def test_an_unknown_button_is_refused() -> None:
    """The error lists the buttons there are."""
    assert split_button("right") == "3"
    with pytest.raises(HarnessError, match="use left, middle"):
        split_button("thumb")


def test_capitals_and_symbols_are_typed_with_shift() -> None:
    """Shift is held around a key that needs it."""

    def keys(text: str) -> list[str]:
        return [step for step in typing(text) if step not in ("key", "sleep", "0.02", "0.04")]

    assert keys("a1") == ["a", "1"]
    assert keys("A") == ["keydown", "Shift_L", "a", "keyup", "Shift_L"]
    assert keys("?") == ["keydown", "Shift_L", "U002F", "keyup", "Shift_L"]
    assert keys("é /") == ["U00E9", "U0020", "U002F"]


@pytest.fixture
def calls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Stand in for xdotool: note what it's asked to do and on which display."""
    tool, calls = tmp_path / "xdotool", tmp_path / "calls"
    tool.write_text(f'#!/bin/sh\necho "$DISPLAY $*" >> "{calls}"\n[ "$2" != bad ] || echo "No such key name" >&2\n')
    tool.chmod(0o700)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    return calls


def test_keys_go_to_the_hidden_display_and_are_let_go_in_reverse(calls: Path) -> None:
    """The modifier goes down first and up last."""
    Controls(":9").press("Alt+H", seconds=0)

    assert calls.read_text().splitlines() == [":9 keydown Alt_L", ":9 keydown h", ":9 keyup h", ":9 keyup Alt_L"]


def test_keys_are_let_go_when_something_fails(calls: Path) -> None:
    """No key stays pressed after an error."""
    with pytest.raises(ZeroDivisionError), Controls(":9").held("W"):
        raise ZeroDivisionError

    assert calls.read_text().splitlines()[-1] == ":9 keyup w"


def test_a_key_xdotool_does_not_know_is_an_error(calls: Path) -> None:
    """Xdotool only complains in its output."""
    with pytest.raises(HarnessError, match="No such key name"):
        Controls(":9").press("bad")


def test_the_mouse_moves_before_it_clicks(calls: Path) -> None:
    """The button goes down at the point, and up again."""
    Controls(":9").click("right", at=(30, 40), seconds=0)
    Controls(":9").click(seconds=0)

    assert calls.read_text().splitlines() == [
        ":9 mousemove 30 40",
        ":9 mousedown 3",
        ":9 mouseup 3",
        ":9 mousedown 1",
        ":9 mouseup 1",
    ]


def test_turning_and_typing_are_passed_on(calls: Path) -> None:
    """A turn to the left is a negative number, not an option."""
    Controls(":9").turn(right=-5, down=10)
    Controls(":9").type("a")

    assert calls.read_text().splitlines() == [":9 mousemove_relative -- -5 10", ":9 key a sleep 0.02"]
