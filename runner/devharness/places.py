"""Where the game, the player's mods and worlds, and the test sessions are."""

import os
import re
from dataclasses import dataclass
from pathlib import Path


class HarnessError(Exception):
    """Something the person running the harness can fix, with a message that says what."""


@dataclass(frozen=True)
class Places:
    """The folders a session uses. Each can be set with an environment variable."""

    game: Path
    """The game's install folder (`DEVHARNESS_GAME_DIR`)."""

    profile: Path
    """The mod manager profile that mods are copied from (`DEVHARNESS_PROFILE_DIR`)."""

    worlds: Path
    """The player's own local worlds, only ever read (`DEVHARNESS_WORLDS_DIR`)."""

    home: Path
    """Everything the harness writes (`DEVHARNESS_HOME_DIR`)."""


def steam_game_dir(steam: Path, app_id: str = "892970", folder: str = "Valheim") -> Path | None:
    """Return the folder Steam installed the game in, looking through all its libraries."""
    libraries = steam / "steamapps" / "libraryfolders.vdf"
    if not libraries.is_file():
        return None
    for library in re.findall(r'"path"\s+"([^"]+)"', libraries.read_text(encoding="utf-8")):
        apps = Path(library) / "steamapps"
        if (apps / f"appmanifest_{app_id}.acf").is_file() and (apps / "common" / folder).is_dir():
            return apps / "common" / folder
    return None


def find_places(profile: str = "Default", env: dict[str, str] | None = None) -> Places:
    """Find the folders for a mod manager profile name; raise HarnessError when the game or profile isn't there."""
    env = dict(os.environ) if env is None else env
    user = Path(env.get("HOME", str(Path.home())))
    config = Path(env.get("XDG_CONFIG_HOME") or user / ".config")
    data = Path(env.get("XDG_DATA_HOME") or user / ".local" / "share")

    game = Path(env["DEVHARNESS_GAME_DIR"]) if env.get("DEVHARNESS_GAME_DIR") else steam_game_dir(data / "Steam")
    if game is None or not (game / "valheim.x86_64").is_file():
        raise HarnessError("Valheim wasn't found. Set DEVHARNESS_GAME_DIR to the folder with valheim.x86_64.")

    profile_dir = Path(
        env.get("DEVHARNESS_PROFILE_DIR") or config / "r2modmanPlus-local" / "Valheim" / "profiles" / profile
    )
    if not (profile_dir / "BepInEx" / "core" / "BepInEx.Preloader.dll").is_file():
        raise HarnessError(
            f"There's no BepInEx in {profile_dir}. Pick another --profile or set DEVHARNESS_PROFILE_DIR."
        )

    return Places(
        game=game,
        profile=profile_dir,
        worlds=Path(env.get("DEVHARNESS_WORLDS_DIR") or config / "unity3d" / "IronGate" / "Valheim" / "worlds_local"),
        home=Path(env.get("DEVHARNESS_HOME_DIR") or data / "devharness"),
    )
