"""Plays the game for a script: looks, moves, presses keys, and waits for things to happen."""

import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from valheim_devharness import session as sessions
from valheim_devharness.client import Client, CommandError
from valheim_devharness.controls import Controls
from valheim_devharness.measuring import Measured, measure
from valheim_devharness.places import HarnessError

Thing = dict[str, Any]

# BepInEx writes `[Error  :BepInEx] text`; what follows on the next lines belongs to it.
LOG_LINE = re.compile(r"^\[(?P<level>\w+) *: *(?P<source>[^\]]*)\] (?P<text>.*)$")


# Closer than this in metres, there's no telling which side something is on.
SAME_SPOT = 0.01


class CheckFailed(AssertionError):  # noqa: N818 - it reads as what it says in a script's output
    """Something a check expected didn't happen."""


def read_log(text: str) -> list[dict[str, str]]:
    """Split a BepInEx log into entries with a level, a source and a text."""
    entries: list[dict[str, str]] = []
    for line in text.splitlines():
        if match := LOG_LINE.match(line):
            entries.append(match.groupdict())
        elif entries:
            entries[-1]["text"] += "\n" + line
    return entries


class Game:
    """One game of the session. Things in the world are dictionaries with at least `id`, `prefab` and `position`.

    In the dedicated server there's no character, so only what doesn't need one works there.
    """

    def __init__(self, running: sessions.Running, client: Client) -> None:
        """Use a running game and a connection to it."""
        self.name = running.name
        self.controls = Controls(running.display)
        self._running = running
        self._client = client

    # Reading the game

    def send(self, command: str, **args: Any) -> Any:  # noqa: ANN401
        """Run one of the mod's commands."""
        return self._client.send(command, **args)

    def state(self) -> dict[str, Any]:
        """Return the character's health, position, inventory, what it looks at, the time and so on."""
        return dict(self.send("state"))

    def find(self, prefab: str | None = None, radius: float = 30) -> list[Thing]:
        """Return the things around the character, nearest first."""
        return list(self.send("find", prefab=prefab, radius=radius))

    def thing(self, thing: Thing) -> Thing:
        """Return how a thing is now."""
        return dict(self.send("thing", id=thing["id"]))

    def exists(self, thing: Thing) -> bool:
        """Whether a thing is still there."""
        return any(found["id"] == thing["id"] for found in self.find(thing["prefab"], radius=200))

    def saved(self, thing: Thing, **fields: str) -> dict[str, Any]:
        """Read values saved on a thing by name and kind, such as `level="int"`."""
        return dict(self.send("read", id=thing["id"], fields=fields))

    def events(self, since: int, kind: str | None = None) -> list[dict[str, Any]]:
        """Return the messages and hits after a number; see `now`."""
        return [event for event in self.send("events", since=since) if kind in (None, event["kind"])]

    def now(self) -> int:
        """Return the number of the last event, to ask for what happens after it."""
        return int(self.state()["lastEvent"])

    def windows(self) -> dict[str, Any]:
        """Return the texts on the screen, and the buttons and fields with where they are."""
        return dict(self.send("windows"))

    def log(self, *levels: str) -> list[dict[str, str]]:
        """Return the BepInEx log's entries, of some levels only if given, such as `Error`."""
        text = self._running.log_file().read_text(encoding="utf-8", errors="replace")
        return [entry for entry in read_log(text) if not levels or entry["level"] in levels]

    def screenshot(self, target: Path) -> Path:
        """Save a picture of the game."""
        return sessions.screenshot(self._running, target)

    def measure(self, seconds: float = 5) -> Measured:
        """Return how fast the game runs and what each mod takes of it. Takes twice the seconds and a little more."""
        return measure(self._client.send, seconds)

    # Changing the world

    def console(self, line: str) -> list[str]:
        """Run a line in the game's console, with cheats on, and return what it printed."""
        return list(self.send("console", line=line))

    def cheat(self, name: str, on: bool) -> None:  # noqa: FBT001
        """Turn a console command that toggles, such as `god` or `ghost`, on or off."""
        for _ in range(2):
            answer = " ".join(self.console(name)).lower()
            if answer.endswith(str(on).lower()):
                return
        msg = f"The console command {name} doesn't turn {'on' if on else 'off'}: it answers {answer!r}."
        raise HarnessError(msg)

    def spawn(
        self,
        prefab: str,
        distance: float = 2,
        level: int = 1,
        *,
        tamed: bool = False,
        position: list[float] | None = None,
    ) -> Thing:
        """Make a thing in front of the character, or at a position."""
        return dict(
            self.send("spawn", prefab=prefab, distance=distance, level=level, tamed=tamed, position=position),
        )

    def remove(self, thing: Thing) -> None:
        """Take a thing out of the world, without killing it."""
        self.send("remove", id=thing["id"])

    def give(self, item: str, count: int = 1, quality: int = 1, *, equip: bool = False) -> dict[str, Any]:
        """Put an item in the inventory, and equip it if asked."""
        return dict(self.send("give", item=item, count=count, quality=quality, equip=equip))

    def select(self, piece: str) -> None:
        """Pick what the tool in hand places, such as `wood_floor`. The console's `nocost on` allows every piece."""
        self.send("select", piece=piece)

    def save_on(self, thing: Thing, name: str, kind: str, value: Any) -> None:  # noqa: ANN401
        """Change a value saved on a thing."""
        self.send("write", id=thing["id"], name=name, kind=kind, value=value)

    # Playing

    def press(self, keys: str, seconds: float = 0.1) -> None:
        """Press a key such as `H` or `Alt+H`, for a while if given."""
        self.controls.press(keys, seconds)

    def move(self, position: list[float], *, ground: bool = True, timeout: float = 5) -> None:
        """Put the character somewhere near, on the ground."""
        deadline = time.monotonic() + timeout
        while True:
            try:
                self.send("move", position=position, ground=ground)
            except CommandError:
                # For a moment after something new turns up there, the place counts as not loaded.
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.1)
            else:
                return

    def look_at(self, target: Thing | list[float], timeout: float = 5) -> None:
        """Turn the camera to a thing or a position."""
        where = {"id": target["id"]} if isinstance(target, dict) else {"position": target}
        self.wait_until(lambda: self.send("look", **where) < 1, f"the camera to turn to {_name(target)}", timeout)

    def stand_by(self, thing: Thing, distance: float = 1.5, timeout: float = 10) -> None:
        """Go next to a thing and look at it, until it's what the crosshair is on."""

        def is_there() -> bool:
            found = self.thing(thing)
            here = self.state()["position"]
            if found["distance"] > distance + 1 or found["distance"] < distance / 2:
                self.move(beside(here, found["position"], distance))
                time.sleep(0.1)
            self.send("look", id=thing["id"])
            time.sleep(0.05)
            state = self.state()
            return thing["id"] in (state["creature"], (state["hover"] or {}).get("id"))

        self.wait_until(is_there, f"the crosshair to be on {_name(thing)}", timeout)

    def click_on(self, text: str, timeout: float = 5) -> None:
        """Click a button or field by its text, or by the end of its path."""
        last = None

        def find() -> dict[str, Any] | None:
            nonlocal last
            for control in self.windows()["controls"]:
                named = plain(control["text"]).lower() == text.lower() or control["path"].endswith(text)
                if named and control["usable"] and control["onTop"]:
                    # Windows slide in, so wait until it stays where it is.
                    moved, last = control["at"] != last, control["at"]
                    return None if moved else dict(control)
            return None

        control = self.wait_until(find, f"a button {text!r} to click", timeout)
        self.controls.click(at=(control["at"][0], control["at"][1]))

    # Checking

    def wait_until(self, ready: Callable[[], Any], what: str, timeout: float = 10) -> Any:  # noqa: ANN401
        """Ask again and again until the answer is true, and return it."""
        deadline = time.monotonic() + timeout
        while True:
            answer = ready()
            if answer:
                return answer
            if time.monotonic() > deadline:
                msg = f"Waited {timeout:g} s for {what}."
                raise CheckFailed(msg)
            time.sleep(0.05)

    def wait_for_message(self, text: str, since: int, timeout: float = 5) -> str:
        """Wait for a message on the screen that contains a text, and return it."""

        def find() -> str | None:
            messages = [plain(event["text"]) for event in self.events(since, "message")]
            return next((message for message in messages if text.lower() in message.lower()), None)

        return str(self.wait_until(find, f"a message with {text!r}", timeout))

    def expect(self, true: Any, what: str) -> None:  # noqa: ANN401
        """Fail the check unless something is true. `what` says what should have been."""
        if not true:
            raise CheckFailed(what)


def plain(text: str) -> str:
    """Return a text without its colour and size tags."""
    return re.sub(r"<[^<>]*>", "", text).strip()


def beside(here: list[float], there: list[float], distance: float) -> list[float]:
    """Return the spot at a distance from `there`, on the side of `here`."""
    east, north = here[0] - there[0], here[2] - there[2]
    length = (east**2 + north**2) ** 0.5
    if length < SAME_SPOT:
        east, north, length = 0, -1, 1
    return [there[0] + east / length * distance, there[1], there[2] + north / length * distance]


def _name(target: Thing | list[float]) -> str:
    return str(target.get("name") or target["prefab"]) if isinstance(target, dict) else str(target)
