"""Tests for finding the game, the profile and the saves."""

from pathlib import Path

import pytest

from valheim_devharness.places import HarnessError, find_places


def make_computer(root: Path) -> dict[str, str]:
    """Lay out a home folder with the game in a second Steam library and one r2modman profile."""
    steam = root / ".local/share/Steam/steamapps"
    library = root / "games"
    (steam).mkdir(parents=True)
    (steam / "libraryfolders.vdf").write_text(f'"0" {{ "path"\t\t"{root}/empty" }}\n"1" {{ "path"\t\t"{library}" }}')
    game = library / "steamapps/common/Valheim"
    game.mkdir(parents=True)
    (game / "valheim.x86_64").touch()
    (library / "steamapps/appmanifest_892970.acf").touch()
    core = root / ".config/r2modmanPlus-local/Valheim/profiles/Dev/BepInEx/core"
    core.mkdir(parents=True)
    (core / "BepInEx.Preloader.dll").touch()
    return {"HOME": str(root)}


def test_finds_the_game_in_any_steam_library(tmp_path: Path) -> None:
    """The library that has the game is the one that counts."""
    places = find_places("Dev", make_computer(tmp_path))

    assert places.game == tmp_path / "games/steamapps/common/Valheim"
    assert places.worlds == tmp_path / ".config/unity3d/IronGate/Valheim/worlds_local"
    assert places.home == tmp_path / ".local/share/devharness"


def test_environment_variables_win(tmp_path: Path) -> None:
    """A folder that is set isn't looked for."""
    env = make_computer(tmp_path) | {"DEVHARNESS_HOME_DIR": "/elsewhere"}

    assert find_places("Dev", env).home == Path("/elsewhere")


def test_the_dedicated_server_is_found_if_there_is_one(tmp_path: Path) -> None:
    """It's a game of its own in Steam, and only some sessions need it."""
    env = make_computer(tmp_path)
    assert find_places("Dev", env).server is None

    server = tmp_path / "games/steamapps/common/Valheim dedicated server"
    server.mkdir()
    (tmp_path / "games/steamapps/appmanifest_896660.acf").touch()
    assert find_places("Dev", env).server == server
    assert find_places("Dev", env | {"DEVHARNESS_SERVER_DIR": "/elsewhere"}).server == Path("/elsewhere")


def test_says_when_the_game_is_missing(tmp_path: Path) -> None:
    """The error says what to set."""
    with pytest.raises(HarnessError, match="Valheim wasn't found"):
        find_places("Dev", {"HOME": str(tmp_path / "nobody")})
