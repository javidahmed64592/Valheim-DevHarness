"""The `devharness` command."""

import argparse
import json
import sys
import time
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from typing import Any

from valheim_devharness import checks
from valheim_devharness import session as sessions
from valheim_devharness.controls import Controls
from valheim_devharness.game import Game
from valheim_devharness.places import HarnessError, Places, find_places
from valheim_devharness.profile import merge_settings, parse_setting

REPO = Path(__file__).resolve().parents[2]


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
        default=REPO / "bin" / "Release" / "DevHarness.dll",
        help="the DevHarness mod (default: this repo's Release build)",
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


def _start(options: argparse.Namespace, places: Places, plan: sessions.Plan) -> sessions.Session:
    """Start a session, and print how long it took."""
    if not options.harness_dll.is_file():
        msg = f"{options.harness_dll} doesn't exist. Build it with `dotnet build -c Release`."
        raise HarnessError(msg)
    began = time.monotonic()
    session, statuses = sessions.start(places, options.harness_dll, plan)
    print(f"{' and '.join(statuses)} playing after {time.monotonic() - began:.0f} s.", flush=True)
    return session


def _statuses(session: sessions.Session) -> dict[str, Any]:
    """Return every game's status by name."""
    statuses = {}
    for game in session.games:
        with game.client() as client:
            statuses[game.name] = client.send("status")
    return statuses


def _check(options: argparse.Namespace, places: Places) -> None:
    """Run a file of checks, in the session that's running or in one of its own."""
    module = checks.load(options.file)
    selected = checks.checks_in(module, options.only)
    plan = _with_options(options, checks.plan(module))
    session = sessions.current(places)
    started = session is None
    if session is None:
        session = _start(options, places, plan)
    elif not session.fits(plan):
        msg = "The running session has other players, mods, builds or settings than these checks need. Stop it first."
        raise HarnessError(msg)
    try:
        output = options.output or places.home / "session" / "checks"
        output.mkdir(parents=True, exist_ok=True)
        with ExitStack() as connections:
            games = {game.name: Game(game, connections.enter_context(game.client())) for game in session.games}
            results = checks.run(module, selected, games, output)
        checks.write_report(results, _statuses(session), output / "report.json")
    finally:
        if started and not options.keep:
            sessions.stop(places, session)
    failed = sum(not result.passed for result in results)
    print(f"{len(results) - failed} of {len(results)} passed. Report: {output / 'report.json'}")
    if failed:
        raise SystemExit(1)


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
