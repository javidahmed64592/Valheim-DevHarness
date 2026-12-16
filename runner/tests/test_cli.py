"""Tests for the `devharness` command line, with stand-ins for the game and the programs around it."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from valheim_devharness import cli
from valheim_devharness.cli import build_parser, main, parse_args, parse_size
from valheim_devharness.places import HarnessError, Places

Run = Callable[..., tuple[int, str, str]]

CHECKS = """
MODS = ["Pets"]

def check_good(game):
    game.expect(game.console("two words") == ["two", "words"], "it should answer")

def check_bad(game):
    game.expect(False, "it should work")
"""


@pytest.fixture
def run(computer: Places, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> Run:
    """Run the command line and return its exit code and what it printed."""

    def find_places(profile: str) -> Places:
        assert profile == "Dev"
        return computer

    monkeypatch.setattr(cli, "find_places", find_places)

    def command(*args: str) -> tuple[int, str, str]:
        monkeypatch.setattr("sys.argv", ["devharness", "--profile", "Dev", *args])
        try:
            code = main()
        except SystemExit as stopped:
            code = int(stopped.code or 0)
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    real_start = cli.sessions.start

    def start(*args: object, **options: object) -> object:
        started = real_start(*args, **options)  # ty: ignore[invalid-argument-type]
        for log in cli.sessions.log_files(computer).values():
            log.write_text("[Info   :Pets] Hello\n")
        return started

    monkeypatch.setattr(cli.sessions, "start", start)
    return command


@pytest.fixture
def dll(computer: Places) -> tuple[str, str]:
    """Name the mod to load."""
    return "--harness-dll", str(computer.home.parent / "DevHarness.dll")


def test_sizes() -> None:
    """A size is two whole numbers with an x between them."""
    assert parse_size("1280x720") == (1280, 720)
    for wrong in ("1280", "x720", "axb"):
        with pytest.raises(HarnessError):
            parse_size(wrong)


def test_arguments_are_a_json_object() -> None:
    """Anything else is refused."""
    assert parse_args('{"prefab": "Boar"}') == {"prefab": "Boar"}
    for wrong in ("Boar", "[1]"):
        with pytest.raises(HarnessError, match="isn't"):
            parse_args(wrong)


def test_start_takes_several_mods() -> None:
    """The mods come first, and then the options."""
    options = build_parser().parse_args(
        ["--profile", "Dev", "start", "BetterHoe", "BetterHammer", "--world", "Dedicated"]
    )

    assert (options.profile, options.mods, options.world) == ("Dev", ["BetterHoe", "BetterHammer"], "Dedicated")


def test_a_session_from_start_to_stop(run: Run, dll: tuple[str, str], tmp_path: Path) -> None:
    """Each command finds the session the first one started."""
    code, out, _ = run("start", "Pets", "--world", "Meadow", *dll)
    assert code == 0
    assert "Harness playing after" in out

    assert json.loads(run("status")[1])["Harness"]["world"] == "Meadow"
    assert json.loads(run("send", "find", '{"prefab": "Boar"}')[1]) == {"prefab": "Boar"}
    assert run("console", "spawn", "Boar")[1] == "spawn\nBoar\n"
    assert run("press", "Alt+H", "--seconds", "0")[0] == 0
    assert run("screenshot", str(tmp_path / "shot.png"))[1] == f"{tmp_path / 'shot.png'}\n"
    assert Path(run("log")[1].strip()).is_file()
    assert run("stop") == (0, "The game closed.\n", "")

    code, _, err = run("status")
    assert code == 1
    assert "No session is running" in err


def test_one_players_game_is_picked_by_name(run: Run, dll: tuple[str, str]) -> None:
    """Without a name it's the first player's. The server takes commands but no keys."""
    assert run("start", "Pets", "--players", "2", "--server", *dll)[0] == 0

    assert list(json.loads(run("status")[1])) == ["Server", "Harness", "Second"]
    assert len(run("log")[1].splitlines()) == 3
    assert json.loads(run("send", "status", "--player", "second")[1])["character"] == "Second"
    assert json.loads(run("send", "status")[1])["character"] == "Harness"
    assert run("console", "--player", "Server", "skiptime", "10")[0] == 0
    code, _, err = run("press", "--player", "Server", "W")
    assert code == 1
    assert "takes no keys" in err


def test_a_mod_that_is_not_built_is_an_error(run: Run) -> None:
    """The error says how to build it."""
    code, _, err = run("start", "--harness-dll", "/nowhere/DevHarness.dll")

    assert code == 1
    assert "dotnet build -c Release" in err


def test_checks_start_and_stop_their_own_session(run: Run, dll: tuple[str, str], tmp_path: Path) -> None:
    """The exit code says whether they all passed, and the report has them all."""
    file = tmp_path / "pets.py"
    file.write_text(CHECKS)

    code, out, _ = run("check", str(file), "--output", str(tmp_path / "out"), *dll)

    assert code == 1
    assert "PASS  good" in out
    assert "FAIL  bad" in out
    assert "1 of 2 passed" in out
    report = json.loads((tmp_path / "out/report.json").read_text())
    assert [check["passed"] for check in report["checks"]] == [True, False]
    assert run("status")[0] == 1


def test_checks_use_a_session_that_fits(run: Run, dll: tuple[str, str], tmp_path: Path) -> None:
    """One that was kept is used again, unless it has other settings than asked for."""
    file = tmp_path / "pets.py"
    file.write_text(CHECKS)

    assert run("check", str(file), "--only", "good", "--keep", *dll)[0] == 0
    code, out, _ = run("check", str(file), "--only", "good")
    assert code == 0
    assert "playing after" not in out

    code, _, err = run("check", str(file), "--set", "me.pets:Bond:Max Level=3")
    assert code == 1
    assert "other players, mods, builds or settings" in err
    assert run("status")[0] == 0
