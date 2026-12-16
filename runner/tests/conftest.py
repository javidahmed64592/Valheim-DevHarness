"""Stand-ins for the game, for tests that talk to it or start it."""

import json
import socket
import sys
import threading
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from valheim_devharness import session as sessions
from valheim_devharness.places import Places

Answer = Callable[[dict], dict | None]
Serve = Callable[[Answer], int]

PYTHON = Path(sys.executable).resolve()

FAKE_GAMESCOPE = """#!/bin/bash
while [ "$1" != -- ]; do shift; done
shift
DISPLAY=:9 GAMESCOPE_WAYLAND_DISPLAY=gamescope-9 "$@"
"""

# Answers like the mod does, as a guest too. The session's world says what goes wrong.
FAKE_GAME = """#!{python}
import glob, json, os, socket, sys, time
dlls = glob.glob(os.environ["DEVHARNESS_HOME"] + "/BepInEx/plugins/*Pets/*.dll")
world = os.environ["DEVHARNESS_WORLD"]
if world == "Crash":
    time.sleep(0.5)
    sys.exit(1)
server = socket.create_server(("127.0.0.1", int(os.environ["DEVHARNESS_PORT"])))
asked = 0
joined = os.environ.get("DEVHARNESS_ROLE") != "guest"
while True:
    connection, _ = server.accept()
    with connection, connection.makefile("rw", encoding="utf-8", newline="\\n") as lines:
        for line in lines:
            request = json.loads(line)
            assert request["token"] == os.environ["DEVHARNESS_TOKEN"]
            phase = {{"Broken": "failed", "Slow": "loading"}}.get(world, "playing" if asked else "loading")
            if request["command"] == "join":
                joined = True
            if not joined:
                phase = "waiting" if asked else "starting"
            asked += 1
            result = {{"phase": phase, "problem": "The world is broken.", "world": world, "game": "1.0", "mods": {{}},
                      "character": os.environ["DEVHARNESS_CHARACTER"], "role": os.environ.get("DEVHARNESS_ROLE")}}
            stubborn = request["command"] == "quit" and world == "Stubborn"
            if request["command"] == "measured":
                # A build called slow makes the frames longer.
                took = 6.0 if any("slow" in open(dll).read() for dll in dlls) else 4.0
                result = {{"frames": [took] * 100, "allocated": 100000, "collections": 1, "untimed": {{}}, "methods": [
                    {{"mod": "Pets", "name": "Pets.Plugin.Update", "role": "update", "patched": [], "calls": 100,
                      "ms": 100.0 * (took - 3.5), "worst": took, "allocated": 0}}] if dlls else []}}
            elif request["command"] not in ("status", "quit"):
                result = request["args"].get("line", "").split() or request["args"]
            answer = {{"id": request["id"], "ok": not stubborn, "result": result, "error": "Not now."}}
            lines.write(json.dumps(answer) + "\\n")
            lines.flush()
            if request["command"] == "quit" and not stubborn:
                os._exit(0)
"""


def write_program(path: Path, text: str) -> None:
    """Write a script that can be run."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(0o700)


def running(port: int = 1, pid: int = 0, folder: Path = Path("/nowhere"), name: str = "Harness") -> sessions.Running:
    """Describe a game as a session does."""
    return sessions.Running(name, port, "token", pid, pid, ":9", "gamescope-9", str(folder), [])


@pytest.fixture
def serve() -> Iterator[Serve]:
    """Stand in for the game: answer each line with what the test's function returns, or hang up on None."""
    listeners = []

    def start(answer: Answer) -> int:
        listener = socket.create_server(("127.0.0.1", 0))
        listeners.append(listener)

        def talk() -> None:
            connection, _ = listener.accept()
            with connection, connection.makefile("rw", encoding="utf-8", newline="\n") as lines:
                for line in lines:
                    reply = answer(json.loads(line))
                    if reply is None:
                        return
                    lines.write(json.dumps(reply) + "\n")
                    lines.flush()

        threading.Thread(target=talk, daemon=True).start()
        return int(listener.getsockname()[1])

    yield start
    for listener in listeners:
        listener.close()


@pytest.fixture
def computer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Places]:
    """Lay out a computer with a game, a profile with one mod, and stand-ins for the programs a session runs."""
    server = tmp_path / "server"
    places = Places(tmp_path / "game", tmp_path / "profile", tmp_path / "worlds", tmp_path / "home", server)
    write_program(places.game / "valheim.x86_64", FAKE_GAME.format(python=PYTHON))
    write_program(server / "valheim_server.x86_64", FAKE_GAME.format(python=PYTHON))
    for folder in (places.profile / "BepInEx/core", places.profile / "BepInEx/plugins/Me-Pets", places.worlds):
        folder.mkdir(parents=True)
    (places.profile / "BepInEx/core/BepInEx.Preloader.dll").touch()
    (places.profile / "doorstop_libs").mkdir()
    (places.profile / "doorstop_libs/libdoorstop_x64.so").touch()
    (places.profile / "BepInEx/plugins/Me-Pets/Pets.dll").write_text("released")
    (tmp_path / "DevHarness.dll").touch()

    programs = tmp_path / "programs"
    write_program(programs / "gamescope", FAKE_GAMESCOPE)
    write_program(programs / "gamescopectl", '#!/bin/bash\n[ -n "$NO_PICTURE" ] || echo picture > "$2"\n')
    write_program(programs / "xdotool", "#!/bin/bash\n")
    monkeypatch.setenv("PATH", f"{programs}:/usr/bin:/bin")

    # The stand-in runs in Python, like these tests, so they can't be told apart by their program.
    monkeypatch.setattr(sessions, "GAME_PROCESS", PYTHON.name)
    monkeypatch.setattr(sessions, "SERVER_PROCESS", PYTHON.name)
    monkeypatch.setattr(sessions, "running_games", list)
    yield places
    session = sessions.current(places)
    if session is not None:
        sessions.stop(places, session)
