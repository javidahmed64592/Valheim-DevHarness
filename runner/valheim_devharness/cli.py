"""The `devharness` command."""

import argparse
import json
import sys
import time
from collections.abc import Generator
from contextlib import ExitStack, contextmanager
from dataclasses import replace
from pathlib import Path
from types import FunctionType, ModuleType
from typing import Any

from valheim_devharness import checks, scenes
from valheim_devharness import session as sessions
from valheim_devharness.controls import Controls
from valheim_devharness.game import Game
from valheim_devharness.places import HarnessError, Places, find_places
from valheim_devharness.profile import merge_settings, needed_by, parse_setting

BUILD = Path(__file__).resolve().parents[2] / "bin" / "Release" / "DevHarness.dll"
"""The mod as built in the repository this runner is in. It isn't there when just the runner is installed."""


def build_parser() -> argparse.ArgumentParser:
    """Describe the command line."""
    parser = argparse.ArgumentParser(prog="devharness", description="Test Valheim mods in the real game, hidden.")
    parser.add_argument("--profile", default="Default", help="r2modman profile to copy mods from (default: Default)")
    commands = parser.add_subparsers(dest="action", required=True)

    start = commands.add_parser("start", help="start the game and wait until the characters are in the world")
    start.add_argument("mods", nargs="*", help="mods to load from the profile; what they depend on comes along")
    start.add_argument("--world", default="DevHarness", help="world to play a copy of; a new one if you have none")
    names = ", ".join(sessions.PLAYERS)
    start.add_argument(
        "--players",
        type=int,
        choices=range(1, len(sessions.PLAYERS) + 1),
        default=1,
        help=f"games that play together, called {names} (default: 1)",
    )
    start.add_argument("--server", action="store_true", help="have them play on a dedicated server")
    _add_session_options(start)

    commands.add_parser("status", help="show what the running session is doing")
    shot = commands.add_parser("screenshot", help="save a picture of the game")
    shot.add_argument("file", type=Path, help="PNG file to write")
    _add_player_option(shot)
    check = commands.add_parser("check", help="run a file of checks in the game and report which passed")
    check.add_argument("file", type=Path, help="Python file with functions called check_...")
    check.add_argument("--only", action="append", default=[], help="run just the checks with this in their name")
    check.add_argument("--keep", action="store_true", help="leave the game running afterwards")
    check.add_argument("--output", type=Path, help="folder for report.json and pictures (default: the session's)")
    _add_session_options(check)
    measure = commands.add_parser("measure", help="measure the frames, the memory and what each mod takes")
    measure.add_argument(
        "file", type=Path, nargs="?", help="Python file with functions called scene_... (default: the game as it is)"
    )
    measure.add_argument(
        "--mod", action="append", default=[], dest="mods", help="a mod to load instead of those the file names"
    )
    measure.add_argument("--only", action="append", default=[], help="just the scenes with this in their name")
    measure.add_argument("--seconds", type=float, default=10, help="how long to measure a scene, twice (default: 10)")
    measure.add_argument(
        "--against",
        action="append",
        default=[],
        metavar="none|DLL|GUID:SECTION:NAME=VALUE",
        help="compare with the game without the mods, with other builds of them, or with other settings",
    )
    measure.add_argument(
        "--rounds", type=int, default=2, help="times to start each of the two to compare, in turns (default: 2)"
    )
    measure.add_argument("--keep", action="store_true", help="leave the game running afterwards")
    measure.add_argument(
        "--output", type=Path, help="JSON file to write (default: measured.json in the harness's folder)"
    )
    _add_player_option(measure)
    _add_session_options(measure)
    console = commands.add_parser("console", help="run a line in the game's console")
    console.add_argument("line", nargs="+")
    _add_player_option(console)
    press = commands.add_parser("press", help="press a key in the game, such as H or Alt+H")
    press.add_argument("keys")
    press.add_argument("--seconds", type=float, default=0.1, help="how long to hold it (default: 0.1)")
    _add_player_option(press)
    send = commands.add_parser("send", help="send one of the mod's commands and print its answer as JSON")
    send.add_argument("command", help="such as state, find, windows or spawn")
    send.add_argument("args", nargs="?", default="{}", help='JSON object, such as \'{"prefab": "Boar"}\'')
    _add_player_option(send)
    commands.add_parser("log", help="print the paths of the session's BepInEx logs")
    commands.add_parser("stop", help="close the game")
    return parser


def _add_player_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--player", help="whose game it's for, or Server (default: the first player's)")


def _add_session_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--set",
        action="append",
        default=[],
        dest="settings",
        metavar="GUID:SECTION:NAME=VALUE",
        help="change a mod's setting for this session; the others keep their defaults",
    )
    parser.add_argument(
        "--use",
        action="append",
        default=[],
        type=Path,
        dest="builds",
        metavar="DLL",
        help="use this build of a mod instead of the profile's, such as bin/Release/MyMod.dll",
    )
    parser.add_argument("--size", default="1280x720", help="size of the hidden display (default: 1280x720)")
    parser.add_argument("--timeout", type=float, default=300, help="seconds to wait for the world (default: 300)")
    parser.add_argument(
        "--harness-dll",
        type=Path,
        help="the DevHarness mod (default: the Release build in this runner's repository, or else the profile's)",
    )


def parse_size(text: str) -> tuple[int, int]:
    """Read a size such as `1280x720`."""
    width, _, height = text.partition("x")
    if not (width.isdigit() and height.isdigit()):
        msg = f"{text} isn't a size like 1280x720."
        raise HarnessError(msg)
    return int(width), int(height)


def parse_args(text: str) -> dict[str, Any]:
    """Read a command's arguments from JSON."""
    try:
        args = json.loads(text)
    except ValueError as error:
        msg = f"{text} isn't JSON: {error}"
        raise HarnessError(msg) from error
    if not isinstance(args, dict):
        msg = f"{text} isn't a JSON object."
        raise HarnessError(msg)
    return args


def _with_options(options: argparse.Namespace, plan: sessions.Plan) -> sessions.Plan:
    """Add what the command line says to a plan. Its settings win over the plan's."""
    return replace(
        plan,
        settings=merge_settings(plan.settings, *map(parse_setting, options.settings)),
        builds=[build.resolve() for build in options.builds],
        size=parse_size(options.size),
        timeout=options.timeout,
    )


def find_harness(places: Places, wanted: Path | None = None) -> Path:
    """Return the DevHarness mod to start the game with; raise HarnessError if there's none."""
    if wanted is None:
        installed = sorted((places.profile / "BepInEx" / "plugins").rglob(BUILD.name))
        wanted = next((dll for dll in (BUILD, *installed) if dll.is_file()), None)
        if wanted is None:
            msg = f"DevHarness isn't in {places.profile}. Install it there with your mod manager, or pick a --profile."
            raise HarnessError(msg)
    if not wanted.is_file():
        msg = f"{wanted} doesn't exist."
        raise HarnessError(msg)
    return wanted


def _start(options: argparse.Namespace, places: Places, plan: sessions.Plan) -> sessions.Session:
    """Start a session, and print how long it took."""
    harness_dll = find_harness(places, options.harness_dll)
    began = time.monotonic()
    session, statuses = sessions.start(places, harness_dll, plan)
    print(f"{' and '.join(statuses)} playing after {time.monotonic() - began:.0f} s.", flush=True)
    return session


def _statuses(session: sessions.Session) -> dict[str, Any]:
    """Return every game's status by name."""
    statuses = {}
    for game in session.games:
        with game.client() as client:
            statuses[game.name] = client.send("status")
    return statuses


@contextmanager
def _session_for(options: argparse.Namespace, places: Places, plan: sessions.Plan) -> Generator[sessions.Session]:
    """Use the session that's running if it fits, or else one that's started for this and stopped afterwards."""
    session = sessions.current(places)
    started = session is None
    if session is None:
        session = _start(options, places, plan)
    elif not session.fits(plan):
        msg = "The running session has other players, mods, builds or settings than this needs. Stop it first."
        raise HarnessError(msg)
    try:
        yield session
    finally:
        if started and not options.keep:
            sessions.stop(places, session)


@contextmanager
def _play(session: sessions.Session) -> Generator[dict[str, Game]]:
    """Connect to every game of a session."""
    with ExitStack() as connections:
        yield {game.name: Game(game, connections.enter_context(game.client())) for game in session.games}


def _check(options: argparse.Namespace, places: Places) -> None:
    """Run a file of checks, in the session that's running or in one of its own."""
    module = checks.load(options.file)
    selected = checks.checks_in(module, options.only)
    plan = _with_options(options, checks.plan(module))
    with _session_for(options, places, plan) as session:
        output = options.output or places.home / "session" / "checks"
        output.mkdir(parents=True, exist_ok=True)
        with _play(session) as games:
            results = checks.run(module, selected, games, output)
        checks.write_report(results, _statuses(session), output / "report.json")
    failed = sum(not result.passed for result in results)
    print(f"{len(results) - failed} of {len(results)} passed. Report: {output / 'report.json'}")
    if failed:
        raise SystemExit(1)


def against(places: Places, plan: sessions.Plan, others: list[str]) -> sessions.Plan:
    """Return a plan to compare with: without its mods, or with other builds of them or other settings."""
    if "none" in others:
        if len(others) > 1:
            msg = "--against none leaves the mods out, so there's nothing else to change."
            raise HarnessError(msg)
        plugins = places.profile / "BepInEx" / "plugins"
        # What they depend on stays, as that's not what the mods themselves take.
        return replace(
            plan,
            mods=needed_by(plugins, plan.mods),
            mods_of={name: needed_by(plugins, mods) for name, mods in plan.mods_of.items()},
        )
    builds = [Path(other).resolve() for other in others if "=" not in other]
    settings = [parse_setting(other) for other in others if "=" in other]
    names = {build.name for build in builds}
    return replace(
        plan,
        builds=[*(build for build in plan.builds if build.name not in names), *builds],
        settings=merge_settings(plan.settings, *settings),
    )


def _measure(options: argparse.Namespace, places: Places) -> None:
    """Measure the game as it is, or a file's scenes, or those scenes with and without a change."""
    output = (options.output or places.home / "measured.json").resolve()
    now: scenes.Rounds = {}
    before: scenes.Rounds | None = None
    if options.file is None:
        session = sessions.current(places)
        if session is None or options.against:
            msg = "Name a file of scenes, or start a session to measure as it is."
            raise HarnessError(msg)
        running = session.game(options.player)
        with running.client() as client:
            now["As it is now"] = [Game(running, client).measure(options.seconds)]
    else:
        module = checks.load(options.file)
        selected = scenes.scenes_in(module, options.only)
        plan = _with_options(options, checks.plan(module))
        if options.mods:
            plan = replace(plan, mods=options.mods, mods_of={})
        if options.against:
            before = {}
            _take_turns(
                options, places, (module, selected), [(against(places, plan, options.against), before), (plan, now)]
            )
        else:
            with _session_for(options, places, plan) as session:
                _measure_scenes(options, session, module, selected, now)
    scenes.write_report(output, now, before)
    print(f"{scenes.report(now, before)}\n\nReport: {output}")


def _take_turns(
    options: argparse.Namespace,
    places: Places,
    what: tuple[ModuleType, list[FunctionType]],
    sides: list[tuple[sessions.Plan, scenes.Rounds]],
) -> None:
    """Measure scenes with two plans, some times each. Every other round goes the other way around.

    What else the computer does changes over time, and that way it's the same for both.
    """
    if sessions.current(places) is not None:
        msg = "A session is running. Stop it first: comparing starts several of its own."
        raise HarnessError(msg)
    if options.rounds < 1 or options.keep:
        msg = "Comparing takes at least one round, and can't leave a game running."
        raise HarnessError(msg)
    for number in range(options.rounds):
        for plan, rounds in sides if number % 2 == 0 else reversed(sides):
            with _session_for(options, places, plan) as session:
                _measure_scenes(options, session, *what, rounds)


def _measure_scenes(
    options: argparse.Namespace,
    session: sessions.Session,
    module: ModuleType,
    selected: list[FunctionType],
    rounds: scenes.Rounds,
) -> None:
    with _play(session) as games:
        scenes.measure(module, selected, games, options.seconds, rounds)


def run(options: argparse.Namespace, places: Places) -> None:
    """Do what the command line asks."""
    if options.action == "log":
        for log in sessions.log_files(places).values():
            print(log)
        return
    if options.action == "start":
        plan = sessions.Plan(
            mods=options.mods,
            world=options.world,
            players=list(sessions.PLAYERS[: options.players]),
            server=options.server,
        )
        print(json.dumps(_statuses(_start(options, places, _with_options(options, plan))), indent=2))
        return
    if options.action == "check":
        _check(options, places)
        return
    if options.action == "measure":
        _measure(options, places)
        return

    session = sessions.current(places)
    if session is None:
        msg = "No session is running. Start one with `devharness start`."
        raise HarnessError(msg)
    if options.action == "status":
        print(json.dumps(_statuses(session), indent=2))
    elif options.action == "stop":
        closed = sessions.stop(places, session)
        print("The game closed." if closed else "The game didn't close by itself, so its process was ended.")
    else:
        _tell(options, session.game(options.player))


def _tell(options: argparse.Namespace, game: sessions.Running) -> None:
    """Do what the command line asks of one game."""
    if options.action == "press":
        if game.name == sessions.SERVER:
            msg = "The dedicated server takes no keys."
            raise HarnessError(msg)
        Controls(game.display).press(options.keys, options.seconds)
    elif options.action == "screenshot":
        print(sessions.screenshot(game, options.file))
    else:
        with game.client() as client:
            if options.action == "send":
                print(json.dumps(client.send(options.command, **parse_args(options.args)), indent=2))
            else:
                print("\n".join(client.send("console", line=" ".join(options.line))))


def main() -> int:
    """Run the command line."""
    options = build_parser().parse_args()
    try:
        run(options, find_places(options.profile))
    except (HarnessError, OSError) as error:
        print(f"devharness: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
