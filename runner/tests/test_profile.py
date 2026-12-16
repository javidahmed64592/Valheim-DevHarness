"""Tests for building the folders a session runs in."""

import json
from pathlib import Path

import pytest

from valheim_devharness.places import HarnessError
from valheim_devharness.profile import (
    build_bepinex,
    copy_world,
    merge_settings,
    needed_by,
    parse_setting,
    select_mods,
    write_settings,
)


def add_mod(plugins: Path, name: str, *needs: str) -> None:
    """Add a mod to a plugins folder."""
    folder = plugins / name
    folder.mkdir(parents=True)
    # Some manifests on Thunderstore start with a byte order mark.
    (folder / "manifest.json").write_text(json.dumps({"dependencies": list(needs)}), encoding="utf-8-sig")


@pytest.fixture
def plugins(tmp_path: Path) -> Path:
    """Make a plugins folder with a few mods that need each other."""
    plugins = tmp_path / "source" / "plugins"
    add_mod(plugins, "Me-Pets", "denikson-BepInExPack_Valheim-5.4.2360", "ValheimModding-Jotunn-2.30.3")
    add_mod(plugins, "ValheimModding-Jotunn", "denikson-BepInExPack_Valheim-5.4.2360")
    add_mod(plugins, "Me-Broken", "Someone-Lost_Mod-1.0.0")
    add_mod(plugins, "Me-Unrelated")
    return plugins


def test_mods_bring_what_they_depend_on_once(plugins: Path) -> None:
    """Dependencies come along, without BepInEx itself."""
    assert [mod.name for mod in select_mods(plugins, ["pets", "Jotunn"])] == ["Me-Pets", "ValheimModding-Jotunn"]


def test_what_mods_need_is_known_without_them(plugins: Path) -> None:
    """A mod that another one needs isn't left when it's one of those left out."""
    assert needed_by(plugins, ["Pets", "Unrelated"]) == ["Jotunn"]
    assert needed_by(plugins, ["pets", "jotunn"]) == []


def test_a_missing_dependency_says_who_needs_it(plugins: Path) -> None:
    """The error names both mods."""
    with pytest.raises(HarnessError, match="Lost_Mod, which Broken needs, isn't in"):
        select_mods(plugins, ["Broken"])


def test_the_session_gets_only_the_chosen_mods_and_default_settings(tmp_path: Path, plugins: Path) -> None:
    """Nothing else of the profile is copied."""
    source = plugins.parent
    (source / "core").mkdir()
    (source / "core" / "BepInEx.dll").touch()
    (source / "config").mkdir()
    (source / "config" / "pets.cfg").touch()
    harness = tmp_path / "DevHarness.dll"
    harness.touch()
    target = tmp_path / "target"
    (target / "plugins" / "Old-Mod").mkdir(parents=True)

    build_bepinex(source, target, select_mods(plugins, ["Jotunn"]), harness)

    assert {path.name for path in (target / "plugins").iterdir()} == {"ValheimModding-Jotunn", "DevHarness"}
    assert (target / "core" / "BepInEx.dll").is_file()
    assert not list((target / "config").iterdir())


def test_worlds_are_copied_in_both_formats(tmp_path: Path) -> None:
    """A world is a folder, or a pair of files from before that."""
    worlds, target = tmp_path / "worlds", tmp_path / "target"
    (worlds / "New").mkdir(parents=True)
    (worlds / "New" / "1.chunk").touch()
    (worlds / "Old.db").touch()
    (worlds / "Old.fwl").touch()

    assert copy_world(worlds, "New", target)
    assert copy_world(worlds, "Old", target)
    assert not copy_world(worlds, "None", target)
    assert sorted(path.name for path in target.iterdir()) == ["New", "Old.db", "Old.fwl"]


def test_settings_are_written_as_bepinex_reads_them(tmp_path: Path) -> None:
    """Later settings win, and true is written in lower case."""
    settings = merge_settings(
        {"me.pets": {"Bond": {"Max Level": 10, "Enabled": True}}},
        parse_setting("me.pets:Bond:Max Level = 3"),
        parse_setting("me.pets:Debug:Names=a=b, c"),
    )
    write_settings(tmp_path, settings)

    text = (tmp_path / "me.pets.cfg").read_text()
    assert text == "[Bond]\nMax Level = 3\nEnabled = true\n\n[Debug]\nNames = a=b, c\n"


@pytest.mark.parametrize("wrong", ["", "me.pets", "me.pets:Bond", "me.pets:Bond:Max Level"])
def test_a_setting_without_all_its_parts_is_refused(wrong: str) -> None:
    """The error shows what one looks like."""
    with pytest.raises(HarnessError, match="isn't a setting"):
        parse_setting(wrong)


def test_settings_stay_in_the_config_folder(tmp_path: Path) -> None:
    """A GUID can't lead out of it."""
    with pytest.raises(HarnessError, match="isn't a mod's GUID"):
        write_settings(tmp_path, {"../elsewhere": {"A": {"B": 1}}})
