import json
from pathlib import Path

import pytest

from devharness.places import HarnessError
from devharness.profile import build_bepinex, copy_world, select_mods


def add_mod(plugins: Path, name: str, *needs: str) -> None:
    folder = plugins / name
    folder.mkdir(parents=True)
    # Some manifests on Thunderstore start with a byte order mark.
    (folder / "manifest.json").write_text(json.dumps({"dependencies": list(needs)}), encoding="utf-8-sig")


@pytest.fixture
def plugins(tmp_path: Path) -> Path:
    plugins = tmp_path / "source" / "plugins"
    add_mod(plugins, "Me-Pets", "denikson-BepInExPack_Valheim-5.4.2360", "ValheimModding-Jotunn-2.30.3")
    add_mod(plugins, "ValheimModding-Jotunn", "denikson-BepInExPack_Valheim-5.4.2360")
    add_mod(plugins, "Me-Broken", "Someone-Lost_Mod-1.0.0")
    add_mod(plugins, "Me-Unrelated")
    return plugins


def test_mods_bring_what_they_depend_on_once(plugins: Path) -> None:
    assert [mod.name for mod in select_mods(plugins, ["pets", "Jotunn"])] == ["Me-Pets", "ValheimModding-Jotunn"]


def test_a_missing_dependency_says_who_needs_it(plugins: Path) -> None:
    with pytest.raises(HarnessError, match="Lost_Mod, which Broken needs, isn't in"):
        select_mods(plugins, ["Broken"])


def test_the_session_gets_only_the_chosen_mods_and_default_settings(tmp_path: Path, plugins: Path) -> None:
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
    worlds, target = tmp_path / "worlds", tmp_path / "target"
    (worlds / "New").mkdir(parents=True)
    (worlds / "New" / "1.chunk").touch()
    (worlds / "Old.db").touch()
    (worlds / "Old.fwl").touch()

    assert copy_world(worlds, "New", target)
    assert copy_world(worlds, "Old", target)
    assert not copy_world(worlds, "None", target)
    assert sorted(path.name for path in target.iterdir()) == ["New", "Old.db", "Old.fwl"]
