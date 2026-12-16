import json
import os
from dataclasses import asdict
from pathlib import Path

import pytest

from devharness.cli import build_parser, parse_size
from devharness.places import HarnessError, Places
from devharness.session import Session, current, process_name


def test_sizes() -> None:
    assert parse_size("1280x720") == (1280, 720)
    for wrong in ("1280", "x720", "axb"):
        with pytest.raises(HarnessError):
            parse_size(wrong)


def test_start_takes_several_mods() -> None:
    options = build_parser().parse_args(
        ["--profile", "Dev", "start", "BetterHoe", "BetterHammer", "--world", "Dedicated"]
    )

    assert (options.profile, options.mods, options.world) == ("Dev", ["BetterHoe", "BetterHammer"], "Dedicated")


def test_processes_are_known_by_their_program() -> None:
    assert (process_name(os.getpid()) or "").startswith("python")
    assert process_name(2**22 + 1) is None


def test_a_session_whose_game_has_closed_is_not_running(tmp_path: Path) -> None:
    places = Places(tmp_path, tmp_path, tmp_path, tmp_path)
    assert current(places) is None
    closed = Session(1, "token", 4194305, 4194305, ":9", "gamescope-9", str(tmp_path))
    (tmp_path / "session.json").write_text(json.dumps(asdict(closed)))
    assert current(places) is None
