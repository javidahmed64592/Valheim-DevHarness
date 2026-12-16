"""Starts, finds and stops the test session. There's one at a time, and it outlives the command that started it."""

import json
import os
import resource
import secrets
import shutil
import signal
import socket
import subprocess
import time
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

from valheim_devharness.client import Client
from valheim_devharness.places import HarnessError, Places
from valheim_devharness.profile import Settings, build_bepinex, copy_world, select_mods, write_settings

GAME_PROCESS = "valheim.x86_64"
STATE_FILE = "session.json"

# Runs inside the hidden display. It notes how to reach that display, then becomes the game, so its process id is the
# game's. The loader is only set here: the display itself must not load it.
LAUNCH_SCRIPT = """#!/bin/bash
set -eu
cd "$DEVHARNESS_GAME"
printf '%s\\n%s\\n%s\\n' "$$" "$DISPLAY" "$GAMESCOPE_WAYLAND_DISPLAY" > "$DEVHARNESS_RUN/display.tmp"
mv "$DEVHARNESS_RUN/display.tmp" "$DEVHARNESS_RUN/display"
export XDG_CONFIG_HOME="$DEVHARNESS_HOME/config"
export SteamAppId=892970 SteamGameId=892970
export DOORSTOP_ENABLED=1 DOORSTOP_TARGET_ASSEMBLY="$DEVHARNESS_HOME/BepInEx/core/BepInEx.Preloader.dll"
export LD_LIBRARY_PATH="$DEVHARNESS_GAME/doorstop_libs:${LD_LIBRARY_PATH:-}"
export LD_PRELOAD="libdoorstop_x64.so${LD_PRELOAD:+:$LD_PRELOAD}"
exec "./valheim.x86_64" "$@"
"""


@dataclass(frozen=True)
class Session:
    """A running test session, as written to `session.json` for the next command to find."""

    port: int
    token: str
    game_pid: int
    display_pid: int
    display: str
    wayland_display: str
    run: str
    mods: list[str] = field(default_factory=list)
    settings: Settings = field(default_factory=dict)

    def client(self, timeout: float = 30) -> Client:
        """Connect to the game."""
        return Client(self.port, self.token, timeout)

    def is_running(self) -> bool:
        """Whether the game is still running."""
        return process_name(self.game_pid) == GAME_PROCESS


def process_name(pid: int) -> str | None:
    """Return the file name of a running process's program, or None when there's no such process."""
    try:
        # A program replaced on disk while it runs has " (deleted)" after its path.
        return Path(os.readlink(f"/proc/{pid}/exe").removesuffix(" (deleted)")).name
    except OSError:
        return None


def running_games() -> list[int]:
    """Return the process ids of every running Valheim client."""
    pids = [int(path.name) for path in Path("/proc").iterdir() if path.name.isdigit()]
    return [pid for pid in pids if process_name(pid) == GAME_PROCESS]


def current(places: Places) -> Session | None:
    """Return the running session, if there is one."""
    state = places.home / STATE_FILE
    if not state.is_file():
        return None
    session = Session(**json.loads(state.read_text(encoding="utf-8")))
    return session if session.is_running() else None


def free_port() -> int:
    """Return a port nothing is listening on."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _expect_ready(places: Places) -> None:
    """Raise HarnessError if something a session needs is missing, or the game is open."""
    games = running_games()
    if games:
        msg = f"Valheim is already running (process {games[0]}). Close it first."
        raise HarnessError(msg)
    if shutil.which("gamescope") is None:
        msg = "gamescope isn't installed. It provides the hidden display."
        raise HarnessError(msg)
    if shutil.which("xdotool") is None:
        msg = "xdotool isn't installed. It presses the keys."
        raise HarnessError(msg)

    if not (places.profile / "BepInEx" / "core" / "BepInEx.Preloader.dll").is_file():
        msg = f"There's no BepInEx in {places.profile}. Pick another --profile or set DEVHARNESS_PROFILE_DIR."
        raise HarnessError(msg)


def start(
    places: Places,
    harness_dll: Path,
    mods: list[str],
    world: str,
    character: str,
    *,
    size: tuple[int, int],
    timeout: float,
    settings: Settings | None = None,
) -> tuple[Session, dict[str, Any]]:
    """Start the game hidden and wait until the character stands in the test world.

    Returns the session and the game's status. When it doesn't get there, the game is stopped and HarnessError says
    why and where the logs are.
    """
    _expect_ready(places)
    home = places.home / "session"
    if home.exists():
        shutil.rmtree(home)
    selected = select_mods(places.profile / "BepInEx" / "plugins", mods)
    build_bepinex(places.profile / "BepInEx", home / "BepInEx", selected, harness_dll)
    write_settings(home / "BepInEx" / "config", settings or {})
    saves = home / "config" / "unity3d" / "IronGate" / "Valheim"
    copy_world(places.worlds, world, saves / "worlds_local")
    (saves / "characters_local").mkdir()

    run = home / "run"
    run.mkdir()
    script = run / "launch.sh"
    script.write_text(LAUNCH_SCRIPT, encoding="utf-8")
    script.chmod(0o700)
    port, token = free_port(), secrets.token_hex(16)
    width, height = (str(value) for value in size)
    environment = {
        **{name: value for name, value in os.environ.items() if name not in ("DISPLAY", "WAYLAND_DISPLAY")},
        "DEVHARNESS_GAME": str(places.game),
        "DEVHARNESS_RUN": str(run),
        "DEVHARNESS_HOME": str(home),
        "DEVHARNESS_PORT": str(port),
        "DEVHARNESS_TOKEN": token,
        "DEVHARNESS_WORLD": world,
        "DEVHARNESS_CHARACTER": character,
    }
    display = ["gamescope", "--backend", "headless", "-W", width, "-H", height, "-w", width, "-h", height, "-r", "60"]
    game = [str(script), "-console", "-screen-width", width, "-screen-height", height, "-screen-fullscreen", "0"]
    with (run / "display.log").open("wb") as log:
        launched = subprocess.Popen(  # noqa: S603  # nosec B603 - our own command, no shell
            [*display, "--", *game],
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    # gamescope crashes as it closes; that's harmless, but don't let it fill the disk with dumps.
    resource.prlimit(launched.pid, resource.RLIMIT_CORE, (0, 0))

    deadline = time.monotonic() + timeout
    session: Session | None = None
    try:
        session = replace(_wait_for_display(launched, run, port, token, deadline), mods=mods, settings=settings or {})
        state = places.home / STATE_FILE
        state.touch(mode=0o600)
        state.write_text(json.dumps(asdict(session)), encoding="utf-8")
        return session, _wait_for_world(session, deadline)
    except BaseException as error:
        if session is not None:
            stop(places, session)
        else:
            launched.terminate()
        if isinstance(error, HarnessError):
            msg = f"{error}\nLogs: {log_file(places)} and {run / 'display.log'}"
            raise HarnessError(msg) from error
        raise


def _wait_for_display(launched: subprocess.Popen[bytes], run: Path, port: int, token: str, deadline: float) -> Session:
    while not (run / "display").is_file():
        if launched.poll() is not None:
            msg = f"The hidden display closed with code {launched.returncode}."
            raise HarnessError(msg)
        if time.monotonic() > deadline:
            msg = "The hidden display didn't start in time."
            raise HarnessError(msg)
        time.sleep(0.1)
    pid, display, wayland_display = (run / "display").read_text(encoding="utf-8").splitlines()
    return Session(port, token, int(pid), launched.pid, display, wayland_display, str(run))


def _wait_for_world(session: Session, deadline: float) -> dict[str, Any]:
    phase = "starting"
    seen = False
    while time.monotonic() < deadline:
        # It's a shell until it becomes the game.
        name = process_name(session.game_pid)
        seen = seen or name == GAME_PROCESS
        if name is None or (seen and name != GAME_PROCESS):
            msg = f"The game closed while it was {phase}."
            raise HarnessError(msg)
        try:
            with session.client() as client:
                status = client.send("status")
        except OSError:  # Not listening yet, or too busy loading to answer.
            time.sleep(0.5)
            continue
        phase = status["phase"]
        if phase == "playing":
            return dict(status)
        if phase == "failed":
            raise HarnessError(status["problem"])
        time.sleep(0.5)
    msg = f"The game was still {phase} when the time ran out."
    raise HarnessError(msg)


def screenshot(session: Session, target: Path) -> Path:
    """Save a picture of the hidden display and return its path."""
    target = target.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.unlink(missing_ok=True)
    environment = {**os.environ, "GAMESCOPE_WAYLAND_DISPLAY": session.wayland_display}
    command = [shutil.which("gamescopectl") or "gamescopectl", "screenshot", str(target)]
    subprocess.run(command, env=environment, check=True, capture_output=True)  # noqa: S603  # nosec B603 - fixed tool
    # The display writes the file after the command returns.
    deadline = time.monotonic() + 10
    size = -1
    while time.monotonic() < deadline:
        if target.is_file() and target.stat().st_size == size > 0:
            return target
        size = target.stat().st_size if target.is_file() else -1
        time.sleep(0.2)
    msg = f"The screenshot {target} wasn't written."
    raise HarnessError(msg)


def stop(places: Places, session: Session, timeout: float = 30) -> bool:
    """Close the game, and end its process if it doesn't close by itself. Return whether it closed by itself."""
    closed = True
    if process_name(session.game_pid) is not None:
        try:
            with session.client(timeout=10) as client:
                client.send("quit")
        except (OSError, HarnessError):
            timeout = 0
        closed = _wait_for_exit(session.game_pid, timeout)
        if not closed:
            os.kill(session.game_pid, signal.SIGTERM)
            if not _wait_for_exit(session.game_pid, 5):
                os.kill(session.game_pid, signal.SIGKILL)
    _wait_for_exit(session.display_pid, 10)
    (places.home / STATE_FILE).unlink(missing_ok=True)
    return closed


def _wait_for_exit(pid: int, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while process_name(pid) is not None:
        if time.monotonic() > deadline:
            return False
        time.sleep(0.2)
    return True


def log_file(places: Places) -> Path:
    """Return the path of the session's BepInEx log, which stays after the game closes."""
    return places.home / "session" / "BepInEx" / "LogOutput.log"
