"""The `devharness` command."""

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

from valheim_devharness import checks
from valheim_devharness import session as sessions
from valheim_devharness.controls import Controls
from valheim_devharness.game import connect
from valheim_devharness.places import HarnessError, Places, find_places
from valheim_devharness.profile import Settings, merge_settings, parse_setting

REPO = Path(__file__).resolve().parents[2]


def build_parser() -> argparse.ArgumentParser:
    """Describe the command line."""
    parser = argparse.ArgumentParser(prog="devharness", description="Test Valheim mods in the real game, hidden.")
    parser.add_argument("--profile", default="Default", help="r2modman profile to copy mods from (default: Default)")
    commands = parser.add_subparsers(dest="action", required=True)

    start = commands.add_parser("start", help="start the game and wait until the character is in the world")
    start.add_argument("mods", nargs="*", help="mods to load from the profile; what they depend on comes along")
    start.add_argument("--world", default="DevHarness", help="world to play a copy of; a new one if you have none")
    start.add_argument("--character", default="Harness", help="name of the new character (default: Harness)")
    _add_session_options(start)

    commands.add_parser("status", help="show what the running session is doing")
    shot = commands.add_parser("screenshot", help="save a picture of the game")
    shot.add_argument("file", type=Path, help="PNG file to write")
    check = commands.add_parser("check", help="run a file of checks in the game and report which passed")
    check.add_argument("file", type=Path, help="Python file with functions called check_...")
    check.add_argument("--only", action="append", default=[], help="run just the checks with this in their name")
    check.add_argument("--keep", action="store_true", help="leave the game running afterwards")
    check.add_argument("--output", type=Path, help="folder for report.json and pictures (default: the session's)")
    _add_session_options(check)
    console = commands.add_parser("console", help="run a line in the game's console")
    console.add_argument("line", nargs="+")
    press = commands.add_parser("press", help="press a key in the game, such as H or Alt+H")
    press.add_argument("keys")
    press.add_argument("--seconds", type=float, default=0.1, help="how long to hold it (default: 0.1)")
    send = commands.add_parser("send", help="send one of the mod's commands and print its answer as JSON")
    send.add_argument("command", help="such as state, find, windows or spawn")
    send.add_argument("args", nargs="?", default="{}", help='JSON object, such as \'{"prefab": "Boar"}\'')
    commands.add_parser("log", help="print the path of the session's BepInEx log")
    commands.add_parser("stop", help="close the game")
    return parser


def _add_session_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--set",
        action="append",
        default=[],
        dest="settings",
        metavar="GUID:SECTION:NAME=VALUE",
        help="change a mod's setting for this session; the others keep their defaults",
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


def _start(
    options: argparse.Namespace, places: Places, mods: list[str], world: str, *, character: str, settings: Settings
) -> dict[str, Any]:
    if not options.harness_dll.is_file():
        msg = f"{options.harness_dll} doesn't exist. Build it with `dotnet build -c Release`."
        raise HarnessError(msg)
    began = time.monotonic()
    size = parse_size(options.size)
    _, status = sessions.start(
        places, options.harness_dll, mods, world, character, size=size, timeout=options.timeout, settings=settings
    )
    print(f"Playing after {time.monotonic() - began:.0f} s.", flush=True)
    return status


def _check(options: argparse.Namespace, places: Places) -> None:
    """Run a file of checks, in the session that's running or in one of its own."""
    module = checks.load(options.file)
    selected = checks.checks_in(module, options.only)
    mods = getattr(module, "MODS", [])
    settings = merge_settings(getattr(module, "SETTINGS", {}), *map(parse_setting, options.settings))
    session = sessions.current(places)
    started = session is None
    if session is None:
        _start(options, places, mods, getattr(module, "WORLD", "DevHarness"), character="Harness", settings=settings)
    elif not set(mods) <= set(session.mods) or settings != session.settings:
        msg = "The running session has other mods or settings than these checks need. Stop it first."
        raise HarnessError(msg)
    try:
        game, client = connect(places)
        with client:
            output = options.output or places.home / "session" / "checks"
            output.mkdir(parents=True, exist_ok=True)
            results = checks.run(module, selected, game, output)
            checks.write_report(results, client.send("status"), output / "report.json")
    finally:
        session = sessions.current(places)
        if started and not options.keep and session is not None:
            sessions.stop(places, session)
    failed = sum(not result.passed for result in results)
    print(f"{len(results) - failed} of {len(results)} passed. Report: {output / 'report.json'}")
    if failed:
        raise SystemExit(1)


def run(options: argparse.Namespace, places: Places) -> None:
    """Do what the command line asks."""
    if options.action == "log":
        print(sessions.log_file(places))
        return
    if options.action == "start":
        settings = merge_settings(*map(parse_setting, options.settings))
        print(
            json.dumps(
                _start(options, places, options.mods, options.world, character=options.character, settings=settings),
                indent=2,
            )
        )
        return
    if options.action == "check":
        _check(options, places)
        return

    session = sessions.current(places)
    if session is None:
        msg = "No session is running. Start one with `devharness start`."
        raise HarnessError(msg)
    if options.action == "status":
        with session.client() as client:
            print(json.dumps(client.send("status"), indent=2))
    elif options.action == "send":
        with session.client() as client:
            print(json.dumps(client.send(options.command, **parse_args(options.args)), indent=2))
    elif options.action == "console":
        with session.client() as client:
            print("\n".join(client.send("console", line=" ".join(options.line))))
    elif options.action == "press":
        Controls(session.display).press(options.keys, options.seconds)
    elif options.action == "screenshot":
        print(sessions.screenshot(session, options.file))
    elif options.action == "stop":
        closed = sessions.stop(places, session)
        print("The game closed." if closed else "The game didn't close by itself, so its process was ended.")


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
