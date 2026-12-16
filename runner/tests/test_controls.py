import os
from pathlib import Path

import pytest

from devharness.controls import Controls, split_button, split_keys, typing
from devharness.places import HarnessError


def test_keys_get_the_names_xdotool_knows() -> None:
    assert split_keys("Alt+H") == ["Alt_L", "h"]
    assert split_keys("f") == ["f"]
    assert split_keys("F5") == ["F5"]
    assert split_keys("Ctrl + Shift + Delete") == ["Control_L", "Shift_L", "Delete"]


@pytest.mark.parametrize("wrong", ["", "+", "Alt+"])
def test_a_missing_key_is_refused(wrong: str) -> None:
    with pytest.raises(HarnessError, match="isn't a key"):
        split_keys(wrong)


def test_an_unknown_button_is_refused() -> None:
    assert split_button("right") == "3"
    with pytest.raises(HarnessError, match="use left, middle"):
        split_button("thumb")


def test_capitals_and_symbols_are_typed_with_shift() -> None:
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
    Controls(":9").press("Alt+H", seconds=0)

    assert calls.read_text().splitlines() == [":9 keydown Alt_L", ":9 keydown h", ":9 keyup h", ":9 keyup Alt_L"]


def test_keys_are_let_go_when_something_fails(calls: Path) -> None:
    with pytest.raises(ZeroDivisionError), Controls(":9").held("W"):
        raise ZeroDivisionError

    assert calls.read_text().splitlines()[-1] == ":9 keyup w"


def test_a_key_xdotool_does_not_know_is_an_error(calls: Path) -> None:
    with pytest.raises(HarnessError, match="No such key name"):
        Controls(":9").press("bad")
