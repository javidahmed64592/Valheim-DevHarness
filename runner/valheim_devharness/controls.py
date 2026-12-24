"""Sends real key presses and mouse movements to the hidden display, so mods see what they'd see from a player."""

import os
import shutil
import subprocess  # nosec B404 - runs a fixed tool, no shell
import time
from collections.abc import Generator
from contextlib import contextmanager

from valheim_devharness.places import HarnessError

# Long enough for the game to see it, even when a frame takes a while.
TAP_SECONDS = 0.1
BUTTONS = {"left": "1", "middle": "2", "right": "3", "wheelup": "4", "wheeldown": "5"}
KEYS = {
    "alt": "Alt_L",
    "backspace": "BackSpace",
    "ctrl": "Control_L",
    "delete": "Delete",
    "down": "Down",
    "enter": "Return",
    "escape": "Escape",
    "left": "Left",
    "right": "Right",
    "shift": "Shift_L",
    "space": "space",
    "tab": "Tab",
    "up": "Up",
}
# Keys that need Shift on the hidden display's keyboard, which has the US layout, with what they are without it.
SHIFTED = dict(zip('!@#$%^&*()_+{}|:"<>?~', "1234567890-=[]\\;',./`", strict=True))


def split_keys(keys: str) -> list[str]:
    """Read a key with the ones held along with it, such as `Alt+H`, into the names xdotool knows."""
    names = [name.strip() for name in keys.split("+")]
    if not all(names):
        msg = f"{keys!r} isn't a key like H, F5 or Alt+H."
        raise HarnessError(msg)
    # A capital letter would make xdotool hold Shift.
    return [KEYS.get(name.lower(), name.lower() if len(name) == 1 else name) for name in names]


def typing(text: str) -> list[str]:
    """Return what xdotool has to do to type a text. The game loses a Shift that comes and goes with its key."""
    steps: list[str] = []
    for letter in text:
        plain = SHIFTED.get(letter, letter.lower())
        if plain != letter and plain.isascii():
            steps += ["keydown", "Shift_L", "sleep", "0.04", "key", _keysym(plain), "sleep", "0.04", "keyup", "Shift_L"]
        else:
            steps += ["key", _keysym(letter)]
        steps += ["sleep", "0.02"]
    return steps


def _keysym(letter: str) -> str:
    """Return X's name for a letter's key: the letter itself for a to z and 0 to 9, or its Unicode number."""
    return letter if letter.isascii() and letter.isalnum() else f"U{ord(letter):04X}"


def split_button(button: str) -> str:
    """Return the number of a mouse button."""
    if button not in BUTTONS:
        msg = f"{button!r} isn't a mouse button: use {', '.join(BUTTONS)}."
        raise HarnessError(msg)
    return BUTTONS[button]


class Controls:
    """The keyboard and mouse of the hidden display. Yours aren't touched."""

    def __init__(self, display: str) -> None:
        """Use an X display."""
        self._display = display

    def press(self, keys: str, seconds: float = TAP_SECONDS) -> None:
        """Press a key, such as `H` or `Alt+H`, and let go after some seconds."""
        with self.held(keys):
            time.sleep(seconds)

    @contextmanager
    def held(self, keys: str) -> Generator[None]:
        """Keep keys pressed during a `with` block."""
        names = split_keys(keys)
        pressed: list[str] = []
        try:
            for name in names:
                pressed.append(name)
                self._xdotool("keydown", name)
                if len(names) > 1:
                    time.sleep(TAP_SECONDS / 2)
            yield
        finally:
            for name in reversed(pressed):
                self._xdotool("keyup", name)

    def type(self, text: str) -> None:
        """Type a text into the field that has the keyboard."""
        self._xdotool(*typing(text))

    def click(self, button: str = "left", at: tuple[int, int] | None = None, seconds: float = TAP_SECONDS) -> None:
        """Press a mouse button, at a point counted in pixels from the top left if given."""
        number = split_button(button)
        if at is not None:
            self.point(at)
            time.sleep(TAP_SECONDS)
        self._xdotool("mousedown", number)
        try:
            time.sleep(seconds)
        finally:
            self._xdotool("mouseup", number)

    def point(self, at: tuple[int, int]) -> None:
        """Move the mouse to a point, counted in pixels from the top left."""
        self._xdotool("mousemove", str(at[0]), str(at[1]))

    def turn(self, right: int, down: int) -> None:
        """Move the mouse by some pixels, which turns the camera while no window is open."""
        self._xdotool("mousemove_relative", "--", str(right), str(down))

    def _xdotool(self, *args: str) -> None:
        environment = {**os.environ, "DISPLAY": self._display}
        command = [shutil.which("xdotool") or "xdotool", *args]
        done = subprocess.run(command, env=environment, capture_output=True, text=True, check=False)  # noqa: S603  # nosec B603 - fixed tool, no shell
        # It answers an unknown key with a message and a 0.
        if done.returncode != 0 or done.stderr.strip():
            msg = f"xdotool {' '.join(args)}: {done.stderr.strip() or done.returncode}"
            raise HarnessError(msg)
