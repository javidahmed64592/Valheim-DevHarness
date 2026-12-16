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


def test_the_harness_comes_from_the_repository_or_the_profile(
    run: Run, computer: Places, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The repository's build is used if there is one, and else the mod as a mod manager installed it."""
    code, _, err = run("start", "--harness-dll", "/nowhere/DevHarness.dll")
    assert code == 1
    assert "/nowhere/DevHarness.dll doesn't exist" in err

    build = computer.home.parent / "bin" / "DevHarness.dll"
    monkeypatch.setattr(cli, "BUILD", build)
    code, _, err = run("start")
    assert code == 1
    assert "Install it there with your mod manager" in err

    installed = computer.profile / "BepInEx" / "plugins" / "Aestelwen-DevHarness" / "DevHarness.dll"
    for dll in (installed, build):
        dll.parent.mkdir()
        dll.touch()
        assert cli.find_harness(computer) == dll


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


SCENES = """
MODS = ["Pets"]

def scene_idle(game):
    game.send("idle")

def scene_busy(game):
    game.send("busy")
"""


@pytest.fixture
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    """Don't wait for the game to settle."""
    monkeypatch.setattr("valheim_devharness.measuring.SETTLE", 0)


@pytest.mark.usefixtures("quick")
def test_the_game_is_measured_as_it_is(run: Run, dll: tuple[str, str], tmp_path: Path) -> None:
    """Without a file, the running session is."""
    code, _, err = run("measure")
    assert code == 1
    assert "Name a file of scenes, or start a session" in err

    assert run("start", "Pets", *dll)[0] == 0
    code, out, _ = run("measure", "--seconds", "0.01", "--output", str(tmp_path / "now.json"))
    assert code == 0
    assert "4.00 ms typically" in out
    assert "500.0 µs  Pets: Pets.Plugin.Update" in out
    assert json.loads((tmp_path / "now.json").read_text())["now"]["As it is now"][0]["fps"] == 250
    assert run("measure", "--against", "none")[0] == 1


@pytest.mark.usefixtures("quick")
def test_scenes_are_measured_in_their_own_session(run: Run, dll: tuple[str, str], tmp_path: Path) -> None:
    """The mods can be others than the file names. Without any, no method is timed."""
    file = tmp_path / "scenes.py"
    file.write_text(SCENES)

    code, out, _ = run("measure", str(file), "--seconds", "0.01", "--only", "idle", *dll)
    assert code == 0
    assert "\nidle\n" in out
    assert "busy" not in out
    assert run("status")[0] == 1

    code, _, err = run("measure", str(file), "--mod", "Cats", *dll)
    assert code == 1
    assert "Cats isn't in" in err


@pytest.mark.usefixtures("quick")
def test_scenes_are_compared_in_turns(
    run: Run, dll: tuple[str, str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every other round starts with the other one, so that what changes over time counts for both."""
    file = tmp_path / "scenes.py"
    file.write_text(SCENES)
    slow = tmp_path / "Pets.dll"
    slow.write_text("slow")
    started: list[tuple[list[str], list[str]]] = []
    real_start = cli.sessions.start

    def start(places: Places, harness_dll: Path, plan: cli.sessions.Plan) -> object:
        started.append((plan.mods, [build.name for build in plan.builds]))
        return real_start(places, harness_dll, plan)

    monkeypatch.setattr(cli.sessions, "start", start)

    code, out, _ = run("measure", str(file), "--seconds", "0.01", "--only", "idle", "--against", str(slow), *dll)
    assert code == 0
    assert "6.00 -> 4.00 ms typically (-2.00, a clear difference" in out
    assert started == [(["Pets"], builds) for builds in (["Pets.dll"], [], [], ["Pets.dll"])]

    started.clear()
    options = ("--rounds", "1", "--use", str(slow), "--against", "none")
    code, out, _ = run("measure", str(file), "--seconds", "0.01", "--only", "idle", *options, *dll)
    assert code == 0
    assert "4.00 -> 6.00 ms typically (+2.00, one round" in out
    assert [mods for mods, _ in started] == [[], ["Pets"]]


def test_what_to_compare_with(computer: Places) -> None:
    """Another build replaces one of the same name, and settings are added to the others."""
    old, other, new = Path("/old/Pets.dll"), Path("/old/Cats.dll"), Path("/new/Pets.dll")
    plan = cli.sessions.Plan(["Pets"], {"Server": ["Pets"]}, [new, other], {"me.pets": {"Bond": {"Max": 3}}})

    assert cli.against(computer, plan, [str(old)]).builds == [other, old]
    changed = cli.against(computer, plan, ["me.pets:Debug:DisabledFeatures=Bite"])
    assert changed.settings == {"me.pets": {"Bond": {"Max": 3}, "Debug": {"DisabledFeatures": "Bite"}}}
    assert changed.builds == plan.builds
    without = cli.against(computer, plan, ["none"])
    assert (without.mods, without.mods_of) == ([], {"Server": []})
    with pytest.raises(HarnessError, match="nothing else to change"):
        cli.against(computer, plan, ["none", str(old)])


def test_comparing_needs_the_game_to_itself(run: Run, dll: tuple[str, str], tmp_path: Path) -> None:
    """It can't use a session that's running, or leave one."""
    file = tmp_path / "scenes.py"
    file.write_text(SCENES)

    for options in (("--keep",), ("--rounds", "0")):
        code, _, err = run("measure", str(file), "--against", "none", *options, *dll)
        assert code == 1
        assert "at least one round" in err
    assert run("start", "Pets", *dll)[0] == 0
    code, _, err = run("measure", str(file), "--against", "none", *dll)
    assert code == 1
    assert "A session is running" in err
