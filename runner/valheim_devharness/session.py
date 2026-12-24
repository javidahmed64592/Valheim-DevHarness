"""Starts, finds and stops the test session. There's one at a time, and it outlives the command that started it.

A session is one hidden game, or several that play together: the first player's world, or a dedicated server's, is
where the others join.
"""

import json
import os
import re
import resource
import secrets
import shutil
import signal
import socket
import subprocess  # nosec B404 - starts the game and takes its pictures, no shell
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from valheim_devharness.client import Client
from valheim_devharness.places import HarnessError, Places
from valheim_devharness.profile import Settings, build_bepinex, copy_world, select_mods, use_builds, write_settings

GAME_PROCESS = "valheim.x86_64"
SERVER_PROCESS = "valheim_server.x86_64"
STATE_FILE = "session.json"

LOADER = Path("doorstop_libs") / "libdoorstop_x64.so"
"""What loads BepInEx into the game, in a mod manager profile. The game's own folder needn't have it."""

SERVER = "Server"
"""The name of the dedicated server among the players."""

PLAYERS = ("Harness", "Second", "Third", "Fourth")
"""The names of the characters, in the order they join."""

# It notes how to reach the display it runs in, if any, then becomes the game, so its process id is the game's. The
# loader is only set here: the display itself must not load it.
LAUNCH_SCRIPT = """#!/bin/bash
set -eu
cd "$DEVHARNESS_GAME"
printf '%s\\n%s\\n%s\\n' "$$" "${DISPLAY:-}" "${GAMESCOPE_WAYLAND_DISPLAY:-}" > "$DEVHARNESS_RUN/display.tmp"
mv "$DEVHARNESS_RUN/display.tmp" "$DEVHARNESS_RUN/display"
export XDG_CONFIG_HOME="$DEVHARNESS_HOME/config"
export SteamAppId=892970 SteamGameId=892970
export DOORSTOP_ENABLED=1 DOORSTOP_TARGET_ASSEMBLY="$DEVHARNESS_HOME/BepInEx/core/BepInEx.Preloader.dll"
export LD_LIBRARY_PATH="$DEVHARNESS_LOADER:$DEVHARNESS_GAME/linux64:${LD_LIBRARY_PATH:-}"
export LD_PRELOAD="libdoorstop_x64.so${LD_PRELOAD:+:$LD_PRELOAD}"
exec "./$DEVHARNESS_PROGRAM" "$@"
"""


@dataclass(frozen=True)
class Plan:
    """What a session starts with."""

    mods: list[str] = field(default_factory=list)
    """The mods every game loads, besides those of `mods_of`."""

    mods_of: dict[str, list[str]] = field(default_factory=dict)
    """The mods of the players, or the server, that don't load the same ones, by name."""

    builds: list[Path] = field(default_factory=list)
    """DLLs to use in place of the profile's, such as one that was just built."""

    settings: Settings = field(default_factory=dict)
    world: str = "DevHarness"
    players: list[str] = field(default_factory=lambda: [PLAYERS[0]])
    server: bool = False
    """Whether the players join a dedicated server, instead of the first player's world."""

    size: tuple[int, int] = (1280, 720)
    timeout: float = 300

    def names(self) -> list[str]:
        """Return the names of the games, with the one the others join first."""
        return [*([SERVER] if self.server else []), *self.players]

    def mods_for(self, name: str) -> list[str]:
        """Return the mods a game loads."""
        return self.mods_of.get(name, self.mods)


@dataclass(frozen=True)
class Running:
    """One of a session's games."""

    name: str
    port: int
    token: str
    game_pid: int
    display_pid: int
    display: str
    wayland_display: str
    folder: str
    mods: list[str]

    def client(self, timeout: float = 30) -> Client:
        """Connect to the game."""
        return Client(self.port, self.token, timeout)

    def is_running(self) -> bool:
        """Whether the game is still running."""
        return process_name(self.game_pid) == (SERVER_PROCESS if self.name == SERVER else GAME_PROCESS)

    def log_file(self) -> Path:
        """Return the path of the game's BepInEx log, which stays after it closes."""
        return log_of(Path(self.folder))


@dataclass(frozen=True)
class Session:
    """A running test session, as written to `session.json` for the next command to find."""

    games: list[Running]
    settings: Settings
    world: str
    builds: list[str] = field(default_factory=list)

    def players(self) -> list[Running]:
        """Return the games with a character, in the order they joined."""
        return [game for game in self.games if game.name != SERVER]

    def server(self) -> Running | None:
        """Return the dedicated server, if there is one."""
        return next((game for game in self.games if game.name == SERVER), None)

    def game(self, name: str | None = None) -> Running:
        """Return a game by name, or the first player's. Raise HarnessError if there's none with that name."""
        if name is None:
            return self.players()[0]
        for game in self.games:
            if game.name.lower() == name.lower():
                return game
        msg = f"There's no {name} in the session, only {', '.join(game.name for game in self.games)}."
        raise HarnessError(msg)

    def fits(self, plan: Plan) -> bool:
        """Whether the session can be used in place of a new one: it has the same games, mods and settings."""
        return (
            {game.name: game.mods for game in self.games} == {name: plan.mods_for(name) for name in plan.names()}
            and self.settings == plan.settings
            and self.world == plan.world
            and self.builds == [str(build) for build in plan.builds]
        )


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
    saved = json.loads(state.read_text(encoding="utf-8"))
    session = Session([Running(**game) for game in saved["games"]], saved["settings"], saved["world"], saved["builds"])
    return session if any(game.is_running() for game in session.games) else None


def _save(places: Places, session: Session) -> None:
    state = places.home / STATE_FILE
    state.touch(mode=0o600)
    state.write_text(json.dumps(asdict(session)), encoding="utf-8")


def free_port() -> int:
    """Return a port nothing is listening on."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _expect_ready(places: Places, plan: Plan) -> None:
    """Raise HarnessError if something a session needs is missing, or the game is open."""
    games = running_games()
    if games:
        msg = f"Valheim is already running (process {games[0]}). Close it first."
        raise HarnessError(msg)
    for program, use in (("gamescope", "provides the hidden display"), ("xdotool", "presses the keys")):
        if shutil.which(program) is None:
            msg = f"{program} isn't installed. It {use}."
            raise HarnessError(msg)
    if not (places.profile / "BepInEx" / "core" / "BepInEx.Preloader.dll").is_file():
        msg = f"There's no BepInEx in {places.profile}. Pick another --profile or set DEVHARNESS_PROFILE_DIR."
        raise HarnessError(msg)
    if not (places.profile / LOADER).is_file():
        msg = f"{places.profile / LOADER}, which loads BepInEx, isn't there. Reinstall BepInEx in the profile."
        raise HarnessError(msg)
    if plan.server and (places.server is None or not (places.server / "valheim_server.x86_64").is_file()):
        msg = "The dedicated server wasn't found. Install it or set DEVHARNESS_SERVER_DIR to its folder."
        raise HarnessError(msg)

    for build in plan.builds:
        if not build.is_file() or not any((places.profile / "BepInEx" / "plugins").rglob(build.name)):
            msg = f"{build} isn't there, or no mod in the profile has a file with that name."
            raise HarnessError(msg)

    names = plan.names()
    if not plan.players or len({name.lower() for name in names}) < len(names):
        msg = "The players need different names, and there has to be one."
        raise HarnessError(msg)
    for name in [*names, *plan.mods_of]:
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*", name) or name not in names:
            msg = f"{name} isn't one of the players, or not a name with just letters and digits."
            raise HarnessError(msg)


def start(places: Places, harness_dll: Path, plan: Plan) -> tuple[Session, dict[str, dict[str, Any]]]:
    """Start the games hidden and wait until every character stands in the test world.

    Returns the session and each game's status by name. When one doesn't get there, they're all stopped and
    HarnessError says why and where the logs are.
    """
    _expect_ready(places, plan)
    home = places.home / "session"
    if home.exists():
        shutil.rmtree(home)
    names = plan.names()
    play_port = free_port() if len(names) > 1 else None
    deadline = time.monotonic() + plan.timeout
    session = Session([], plan.settings, plan.world, [str(build) for build in plan.builds])
    name = names[0]
    try:
        # All at once, as starting takes longest. The others wait in the main menu until there's a world to join.
        for name in names:
            session.games.append(_launch(places, harness_dll, plan, name, play_port=play_port, deadline=deadline))
            _save(places, session)
        statuses = {}
        for game in session.games:
            name = game.name
            if statuses:
                _wait_for(game, "waiting", deadline)
                with game.client() as client:
                    client.send("join")
            statuses[name] = _wait_for(game, "playing", deadline)
        for game in session.games:
            with game.client() as client:
                statuses[game.name] = dict(client.send("status"))
    except BaseException as error:
        stop(places, session)
        if isinstance(error, HarnessError):
            who = f"{name}: " if len(names) > 1 else ""
            msg = f"{who}{error}\nLogs: {log_of(home / name)} and {home / name / 'run' / 'display.log'}"
            raise HarnessError(msg) from error
        raise
    return session, statuses


def _launch(
    places: Places, harness_dll: Path, plan: Plan, name: str, *, play_port: int | None, deadline: float
) -> Running:
    """Give a game its own folder and start it there."""
    is_server = name == SERVER
    is_host = name == plan.names()[0]
    folder = places.home / "session" / name
    mods = plan.mods_for(name)
    selected = select_mods(places.profile / "BepInEx" / "plugins", mods)
    build_bepinex(places.profile / "BepInEx", folder / "BepInEx", selected, harness_dll)
    use_builds(folder / "BepInEx" / "plugins", plan.builds)
    write_settings(folder / "BepInEx" / "config", plan.settings)
    saves = folder / "config" / "unity3d" / "IronGate" / "Valheim"
    (saves / "characters_local").mkdir(parents=True)
    if is_host:
        copy_world(places.worlds, plan.world, saves / "worlds_local")

    run = folder / "run"
    run.mkdir()
    script = run / "launch.sh"
    script.write_text(LAUNCH_SCRIPT, encoding="utf-8")
    script.chmod(0o700)
    port, token = free_port(), secrets.token_hex(16)
    role = "server" if is_server else "host" if is_host else "guest"
    environment = {
        **{variable: value for variable, value in os.environ.items() if variable not in ("DISPLAY", "WAYLAND_DISPLAY")},
        "DEVHARNESS_GAME": str(places.server if is_server else places.game),
        "DEVHARNESS_PROGRAM": "valheim_server.x86_64" if is_server else "valheim.x86_64",
        "DEVHARNESS_LOADER": str((places.profile / LOADER).parent),
        "DEVHARNESS_RUN": str(run),
        "DEVHARNESS_HOME": str(folder),
        "DEVHARNESS_PORT": str(port),
        "DEVHARNESS_TOKEN": token,
        "DEVHARNESS_WORLD": plan.world,
        "DEVHARNESS_CHARACTER": name,
        **({"DEVHARNESS_ROLE": role, "DEVHARNESS_PLAY_PORT": str(play_port)} if play_port else {}),
    }
    width, height = (str(value) for value in plan.size)
    if is_server:
        # Steam isn't told about the server, but the game still wants a port of its own for it.
        options = ["-name", name, "-world", plan.world, "-port", str(free_port()), "-public", "0"]
        command = [str(script), "-batchmode", "-nographics", *options]
    else:
        display = ["gamescope", "--backend", "headless", "-W", width, "-H", height, "-w", width, "-h", height]
        options = ["-console", "-screen-width", width, "-screen-height", height, "-screen-fullscreen", "0"]
        command = [*display, "-r", "60", "--", str(script), *options]
    with (run / "display.log").open("wb") as log:
        launched = subprocess.Popen(  # noqa: S603  # nosec B603 - our own command, no shell
            command,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    # gamescope crashes as it closes; that's harmless, but don't let it fill the disk with dumps.
    resource.prlimit(launched.pid, resource.RLIMIT_CORE, (0, 0))
    try:
        pid, x_display, wayland_display = _wait_for_display(launched, run, deadline)
    except BaseException:
        launched.terminate()
        raise
    return Running(name, port, token, pid, launched.pid, x_display, wayland_display, str(folder), mods)


def _wait_for_display(launched: subprocess.Popen[bytes], run: Path, deadline: float) -> tuple[int, str, str]:
    """Wait until the game starts in its display. Return its process id and how to reach the display."""
    while not (run / "display").is_file():
        if launched.poll() is not None:
            msg = f"The hidden display closed with code {launched.returncode}."
            raise HarnessError(msg)
        if time.monotonic() > deadline:
            msg = "The hidden display didn't start in time."
            raise HarnessError(msg)
        time.sleep(0.1)
    pid, display, wayland_display = (run / "display").read_text(encoding="utf-8").split("\n")[:3]
    return int(pid), display, wayland_display


def _wait_for(game: Running, wanted: str, deadline: float) -> dict[str, Any]:
    """Wait until a game is as far as wanted, and return its status."""
    phase = "starting"
    seen = False
    while time.monotonic() < deadline:
        # It's a shell until it becomes the game.
        name = process_name(game.game_pid)
        seen = seen or game.is_running()
        if name is None or (seen and not game.is_running()):
            msg = f"The game closed while it was {phase}."
            raise HarnessError(msg)
        try:
            with game.client() as client:
                status = client.send("status")
        except OSError:  # Not listening yet, or too busy loading to answer.
            time.sleep(0.5)
            continue
        phase = status["phase"]
        if phase == wanted:
            return dict(status)
        if phase == "failed":
            raise HarnessError(status["problem"])
        time.sleep(0.5)
    msg = f"The game was still {phase} when the time ran out."
    raise HarnessError(msg)


def screenshot(game: Running, target: Path) -> Path:
    """Save a picture of a game's hidden display and return its path."""
    if game.name == SERVER:
        msg = "The dedicated server has no picture."
        raise HarnessError(msg)
    target = target.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.unlink(missing_ok=True)
    environment = {**os.environ, "GAMESCOPE_WAYLAND_DISPLAY": game.wayland_display}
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
    """Close the games, and end those that don't close by themselves. Return whether they all closed by themselves."""
    # The one whose world it is goes last, so the others can say goodbye.
    closed = [_stop_game(game, timeout) for game in reversed(session.games)]
    (places.home / STATE_FILE).unlink(missing_ok=True)
    return all(closed)


def _stop_game(game: Running, timeout: float) -> bool:
    closed = True
    if process_name(game.game_pid) is not None:
        try:
            with game.client(timeout=10) as client:
                client.send("quit")
        except (OSError, HarnessError):
            timeout = 0
        closed = _wait_for_exit(game.game_pid, timeout)
        if not closed:
            os.kill(game.game_pid, signal.SIGTERM)
            if not _wait_for_exit(game.game_pid, 5):
                os.kill(game.game_pid, signal.SIGKILL)
    _wait_for_exit(game.display_pid, 10)
    return closed


def _wait_for_exit(pid: int, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while process_name(pid) is not None:
        if time.monotonic() > deadline:
            return False
        time.sleep(0.2)
    return True


def log_of(folder: Path) -> Path:
    """Return the path of the BepInEx log of a game, from its folder."""
    return folder / "BepInEx" / "LogOutput.log"


def log_files(places: Places) -> dict[str, Path]:
    """Return the logs of the running or last session's games, by name."""
    folders = sorted((places.home / "session").glob("*/run"))
    return {run.parent.name: log_of(run.parent) for run in folders}
