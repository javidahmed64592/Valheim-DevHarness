"""The `devharness` command."""

import argparse
import json
import sys
import time
from pathlib import Path

from devharness import session as sessions
from devharness.places import HarnessError, Places, find_places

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
    start.add_argument("--size", default="1280x720", help="size of the hidden display (default: 1280x720)")
    start.add_argument("--timeout", type=float, default=300, help="seconds to wait for the world (default: 300)")
    start.add_argument(
        "--harness-dll",
        type=Path,
        default=REPO / "bin" / "Release" / "DevHarness.dll",
        help="the DevHarness mod (default: this repo's Release build)",
    )

    commands.add_parser("status", help="show what the running session is doing")
    shot = commands.add_parser("screenshot", help="save a picture of the game")
    shot.add_argument("file", type=Path, help="PNG file to write")
    commands.add_parser("log", help="print the path of the session's BepInEx log")
    commands.add_parser("stop", help="close the game")
    return parser


def parse_size(text: str) -> tuple[int, int]:
    """Read a size such as `1280x720`."""
    width, _, height = text.partition("x")
    if not (width.isdigit() and height.isdigit()):
        raise HarnessError(f"{text} isn't a size like 1280x720.")
    return int(width), int(height)


def run(options: argparse.Namespace, places: Places) -> None:
    """Do what the command line asks."""
    if options.action == "log":
        print(sessions.log_file(places))
        return
    if options.action == "start":
        if not options.harness_dll.is_file():
            raise HarnessError(f"{options.harness_dll} doesn't exist. Build it with `dotnet build -c Release`.")
        began = time.monotonic()
        _, status = sessions.start(
            places,
            options.harness_dll,
            options.mods,
            options.world,
            options.character,
            parse_size(options.size),
            options.timeout,
        )
        print(f"Playing after {time.monotonic() - began:.0f} s.")
        print(json.dumps(status, indent=2))
        return

    session = sessions.current(places)
    if session is None:
        raise HarnessError("No session is running. Start one with `devharness start`.")
    if options.action == "status":
        with session.client() as client:
            print(json.dumps(client.send("status"), indent=2))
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
