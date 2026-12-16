"""Builds the folders a session runs in: its own BepInEx with only the mods asked for, and its own saves."""

import json
import re
import shutil
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from valheim_devharness.places import HarnessError

BEPINEX = "BepInExPack_Valheim"
HARNESS = "DevHarness"

# Settings by mod GUID, section and name: {"author.mod": {"General": {"Enabled": False}}}
Settings = dict[str, dict[str, dict[str, Any]]]


def plugin_folders(plugins: Path) -> dict[str, Path]:
    """Return a profile's mod folders by lower-case mod name (`Aestelwen-BetterHoe` is `betterhoe`)."""
    folders = sorted(path for path in plugins.iterdir() if path.is_dir())
    return {folder.name.split("-", 1)[-1].lower(): folder for folder in folders}


def dependencies(folder: Path) -> list[str]:
    """Return the names of the mods a mod's manifest depends on, without BepInEx itself."""
    manifest = folder / "manifest.json"
    if not manifest.is_file():
        return []
    listed = json.loads(manifest.read_text(encoding="utf-8-sig")).get("dependencies", [])
    names = [match.group(1) for entry in listed if (match := re.fullmatch(r"[^-]+-(.+)-\d+\.\d+\.\d+", entry))]
    return [name for name in names if name != BEPINEX]


def select_mods(plugins: Path, wanted: Iterable[str]) -> list[Path]:
    """Return the folders of the wanted mods and all they depend on; raise HarnessError if one is missing."""
    available = plugin_folders(plugins)
    selected: dict[str, Path] = {}
    queue = [(name, None) for name in wanted]
    while queue:
        name, needed_by = queue.pop(0)
        key = name.lower()
        if key in selected:
            continue
        if key not in available:
            reason = f", which {needed_by} needs," if needed_by else ""
            msg = f"{name}{reason} isn't in {plugins}."
            raise HarnessError(msg)
        selected[key] = available[key]
        queue.extend((dependency, name) for dependency in dependencies(available[key]))
    return list(selected.values())


def needed_by(plugins: Path, mods: Iterable[str]) -> list[str]:
    """Return the names of everything some mods depend on, without those mods."""
    names = {name.lower() for name in mods}
    selected = [folder.name.split("-", 1)[-1] for folder in select_mods(plugins, names)]
    return [name for name in selected if name.lower() not in names]


def use_builds(plugins: Path, builds: Iterable[Path]) -> None:
    """Replace the mods' DLLs with builds of the same name. A mod that isn't loaded is left out."""
    for build in builds:
        for dll in plugins.rglob(build.name):
            shutil.copy2(build, dll)


def build_bepinex(source: Path, target: Path, mods: Iterable[Path], harness_dll: Path) -> None:
    """Make a fresh BepInEx folder: the source's core, the chosen mods, the harness, and default settings."""
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(source / "core", target / "core")
    (target / "config").mkdir()
    (target / "patchers").mkdir()
    plugins = target / "plugins"
    plugins.mkdir()
    for mod in mods:
        shutil.copytree(mod, plugins / mod.name)
    (plugins / HARNESS).mkdir()
    shutil.copy2(harness_dll, plugins / HARNESS / harness_dll.name)


def parse_setting(text: str) -> Settings:
    """Read a setting such as `author.mod:Section:Name=Value`."""
    match = re.fullmatch(r"([^:]+):([^:]+):([^=]+)=(.*)", text)
    if match is None:
        msg = f"{text!r} isn't a setting like author.mod:Section:Name=Value."
        raise HarnessError(msg)
    guid, section, name, value = match.groups()
    return {guid: {section: {name.strip(): value.strip()}}}


def merge_settings(*several: Settings) -> Settings:
    """Put settings together; later ones win."""
    merged: Settings = {}
    for settings in several:
        for guid, sections in settings.items():
            for section, values in sections.items():
                merged.setdefault(guid, {}).setdefault(section, {}).update(values)
    return merged


def write_settings(config: Path, settings: Settings) -> None:
    """Write the mods' config files with just these settings. BepInEx fills in the others when the mod loads."""
    for guid, sections in settings.items():
        if "/" in guid:
            msg = f"{guid!r} isn't a mod's GUID."
            raise HarnessError(msg)
        lines = []
        for section, values in sections.items():
            lines += [f"[{section}]", *(f"{name} = {_setting_text(value)}" for name, value in values.items()), ""]
        (config / f"{guid}.cfg").write_text("\n".join(lines), encoding="utf-8")


def _setting_text(value: Any) -> str:  # noqa: ANN401
    return str(value).lower() if isinstance(value, bool) else str(value)


def copy_world(worlds: Path, name: str, target: Path) -> bool:
    """Copy a world into the session's worlds folder. Return whether there was one to copy; otherwise it'll be new."""
    target.mkdir(parents=True, exist_ok=True)
    found = False
    if (worlds / name).is_dir():
        shutil.copytree(worlds / name, target / name)
        found = True
    for suffix in (".db", ".fwl"):
        if (worlds / f"{name}{suffix}").is_file():
            shutil.copy2(worlds / f"{name}{suffix}", target)
            found = True
    return found
