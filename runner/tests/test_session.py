"""Tests for starting, finding and stopping a session, with a stand-in for the game."""

import json
import os
import shutil
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path

import pytest

from valheim_devharness import session as sessions
from valheim_devharness.places import HarnessError, Places
from valheim_devharness.session import Session, current, log_file, process_name, running_games, screenshot, stop


def start(places: Places, world: str = "Meadow", timeout: float = 20) -> tuple[Session, dict]:
    """Start a session with the one mod there is."""
    return sessions.start(
        places,
        places.home.parent / "DevHarness.dll",
        ["Pets"],
        world,
        "Harness",
        size=(640, 360),
        timeout=timeout,
        settings={"me.pets": {"Bond": {"Max Level": 3}}},
    )


def test_processes_are_known_by_their_program() -> None:
    """A process is known by the file it runs, and one that isn't there by nothing."""
    assert (process_name(os.getpid()) or "").startswith("python")
    assert process_name(2**22 + 1) is None


def test_running_games_are_found(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every process of the game's program is found."""
    monkeypatch.setattr(sessions, "GAME_PROCESS", process_name(os.getpid()))
    assert os.getpid() in running_games()


def test_a_session_whose_game_has_closed_is_not_running(tmp_path: Path) -> None:
    """What's left of a session isn't one."""
    places = Places(tmp_path, tmp_path, tmp_path, tmp_path)
    assert current(places) is None
    closed = Session(1, "token", 4194305, 4194305, ":9", "gamescope-9", str(tmp_path))
    (tmp_path / "session.json").write_text(json.dumps(asdict(closed)))
    assert current(places) is None


def test_a_session_starts_is_found_again_and_stops(computer: Places) -> None:
    """The game starts with its own mods, settings and saves, and closes when asked."""
    session, status = start(computer)

    assert (status["phase"], status["world"]) == ("playing", "Meadow")
    assert (session.display, session.wayland_display) == (":9", "gamescope-9")
    assert current(computer) == session
    bepinex = log_file(computer).parent
    assert sorted(folder.name for folder in (bepinex / "plugins").iterdir()) == ["DevHarness", "Me-Pets"]
    assert "Max Level = 3" in (bepinex / "config/me.pets.cfg").read_text()
    assert (computer.home / "session.json").stat().st_mode & 0o077 == 0

    assert stop(computer, session)
    assert current(computer) is None
    assert process_name(session.game_pid) is None
    assert not (computer.home / "session.json").exists()


def test_a_game_that_will_not_close_is_ended(computer: Places) -> None:
    """A game that refuses to quit is ended, and the answer says so."""
    session, _ = start(computer, "Stubborn")

    assert not stop(computer, session)
    assert process_name(session.game_pid) is None


def test_the_last_sessions_folder_is_thrown_away(computer: Places) -> None:
    """Nothing of the last session is left in the next one."""
    old = computer.home / "session" / "old"
    old.mkdir(parents=True)

    start(computer)

    assert not old.exists()


@pytest.mark.parametrize(
    ("world", "timeout", "problem"),
    [
        ("Crash", 20, "The game closed while it was starting"),
        ("Broken", 20, "The world is broken"),
        ("Slow", 2, "still loading when the time ran out"),
    ],
)
def test_a_start_that_fails_says_why_and_leaves_nothing_running(
    computer: Places, world: str, timeout: float, problem: str
) -> None:
    """The reason and the logs are named, and the game is stopped."""
    with pytest.raises(HarnessError, match=rf"(?s){problem}.*Logs: "):
        start(computer, world, timeout)

    assert current(computer) is None


def test_a_display_that_does_not_come_up_is_an_error(computer: Places) -> None:
    """A display that closes, or never says how to reach it, is named."""
    gamescope = shutil.which("gamescope")
    assert gamescope is not None
    Path(gamescope).write_text("#!/bin/bash\nexit 3\n")
    with pytest.raises(HarnessError, match="hidden display closed with code 3"):
        start(computer)

    Path(gamescope).write_text("#!/bin/bash\nexec sleep 30\n")
    with pytest.raises(HarnessError, match="didn't start in time"):
        start(computer, timeout=0.5)


def test_what_is_missing_is_named_before_anything_starts(computer: Places, monkeypatch: pytest.MonkeyPatch) -> None:
    """An open game, a missing profile and missing programs each have their own message."""
    with monkeypatch.context() as patched:
        patched.setattr(sessions, "running_games", lambda: [42])
        with pytest.raises(HarnessError, match=r"already running \(process 42\)"):
            start(computer)
    for program, message in (("xdotool", "It presses the keys"), ("gamescope", "It provides the hidden display")):
        with monkeypatch.context() as patched:
            patched.setattr(sessions.shutil, "which", lambda name, missing=program: None if name == missing else name)
            with pytest.raises(HarnessError, match=message):
                start(computer)
    (computer.profile / "BepInEx/core/BepInEx.Preloader.dll").unlink()
    with pytest.raises(HarnessError, match="no BepInEx in"):
        start(computer)


def test_an_unexpected_error_stops_the_game_too(computer: Places, monkeypatch: pytest.MonkeyPatch) -> None:
    """Ctrl+C while the game loads doesn't leave it running."""

    def interrupt(*_: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(sessions, "_wait_for_world", interrupt)
    with pytest.raises(KeyboardInterrupt):
        start(computer)
    assert current(computer) is None


def test_screenshots_are_saved(computer: Places, monkeypatch: pytest.MonkeyPatch) -> None:
    """A picture is waited for, its folder is made, and one that never comes is an error."""
    session = Session(1, "token", os.getpid(), os.getpid(), ":9", "gamescope-9", str(computer.home))
    target = computer.home / "pictures" / "shot.png"
    assert screenshot(session, target) == target
    assert target.read_text() == "picture\n"

    monkeypatch.setenv("NO_PICTURE", "1")
    clock = iter(range(0, 1000, 5))
    monkeypatch.setattr(sessions.time, "monotonic", lambda: next(clock))
    with pytest.raises(HarnessError, match="wasn't written"):
        screenshot(session, target)


def test_a_process_that_ignores_everything_is_killed(computer: Places) -> None:
    """A game that hangs, so it neither answers nor ends when asked, is killed."""
    ignore = "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print(1, flush=True); time.sleep(60)"
    hung = subprocess.Popen([sys.executable, "-c", ignore], stdout=subprocess.PIPE)  # noqa: S603
    assert hung.stdout is not None
    hung.stdout.readline()
    session = Session(1, "token", hung.pid, hung.pid, ":9", "gamescope-9", str(computer.home))
    began = time.monotonic()

    assert not stop(computer, session)

    assert hung.wait(timeout=5) == -9
    assert time.monotonic() - began < 20
