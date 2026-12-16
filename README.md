[![CI](https://img.shields.io/github/actions/workflow/status/javidahmed64592/valheim-devharness/ci.yml?branch=main&style=flat-square&label=CI&logo=github)](https://github.com/javidahmed64592/valheim-devharness/actions/workflows/ci.yml)
[![Package](https://img.shields.io/github/actions/workflow/status/javidahmed64592/valheim-devharness/package.yml?branch=main&style=flat-square&label=Package&logo=github)](https://github.com/javidahmed64592/valheim-devharness/actions/workflows/package.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

# DevHarness

Lets scripts and AI agents test your mods in the real game: starts Valheim hidden in a throwaway test world, drives it and reports back. Does nothing in normal play.

There are two parts:

- **The mod** loads the test world and answers commands. It only wakes up when the runner starts the game. With it installed in a normal profile, nothing happens.
- **The runner**, in [`runner/`](https://github.com/javidahmed64592/Valheim-DevHarness/tree/main/runner), starts the game on a hidden display, plays it with real key presses, and reports which of your checks passed.

The [guide](https://javidahmed64592.github.io/Valheim-DevHarness/) has everything; this page is the short version.

## What You Need

- Linux with Steam running, and Valheim installed. Don't have Valheim open yourself: the runner won't start a second one.
- An [r2modman](https://thunderstore.io/c/valheim/p/ebkr/r2modman/) profile with BepInEx, this mod and the mods you want to test.
- [gamescope](https://github.com/ValveSoftware/gamescope) for the hidden display, `xdotool` for the keys and mouse, and [uv](https://docs.astral.sh/uv/) to install the runner.
- For tests on a dedicated server: Valheim dedicated server from Steam. It doesn't need BepInEx.

Other systems aren't supported.

## Installing

Install this mod in the profile with r2modman, then the runner:

```bash
uv tool install "git+https://github.com/javidahmed64592/Valheim-DevHarness#subdirectory=runner"
```

Update both together: the mod in r2modman, and the runner with `uv tool upgrade valheim-devharness`.

## Using It

`Dev` is the name of the r2modman profile here:

```bash
devharness --profile Dev start BetterHoe --world MyWorld   # returns once the character is in the world
devharness press Alt+H                                     # a real key press; hold it with --seconds 2
devharness console spawn Boar 2                            # any console command, cheats included
devharness send state                                      # what's going on, as JSON
devharness screenshot picture.png
devharness stop
```

- `start` loads only the mods you name and the ones they depend on, with default settings. Change one with `--set "author.mod:Section:Name=Value"`.
- `--use path/to/MyMod.dll` tests that build in place of the one in the profile.
- `--world` plays a copy of one of your local worlds. Without it, the world is new, always with the same seed.
- The character is always new, the game is muted, and it keeps running until `stop`.
- Keys and clicks go to the hidden display only, so mods see a real keyboard and mouse while you keep using yours.

### Checks

A file of checks is Python. Every function called `check_...` gets a [`Game`](https://github.com/javidahmed64592/Valheim-DevHarness/blob/main/runner/valheim_devharness/game.py) to play:

```python
MODS = ["BondedCompanion"]

def check_bonding(game):
    """H bonds a tame boar."""
    boar = game.spawn("Boar", tamed=True)
    game.stand_by(boar)
    since = game.now()
    game.press("H")
    game.wait_for_message("is now your companion", since)
```

```bash
devharness --profile Dev check checks.py
```

It starts the game, prints `PASS` or `FAIL` for each check, and saves a report and a picture of each failure. A check also fails when anything logs an error while it runs.

### Measuring

`measure` shows how long frames take, how much memory they use up, and what each mod and each of its methods takes of them. With `--against` it compares that with the game without the mod, with another build of it or with other settings:

```bash
devharness --profile Dev measure everyday.py --mod BetterHammer --against none
```

```
A hammer in hand, with a workbench to place in front.
  frame    2.76 -> 3.06 ms typically (+0.30, a clear difference: rounds of the same build differ by up to 0.11)
  mods         0.6 µs ->    80.6 µs a frame
               0.0 µs ->    56.2 µs  Better Hammer
               0.6 µs ->    24.5 µs  Jotunn
```

[`everyday.py`](https://raw.githubusercontent.com/javidahmed64592/Valheim-DevHarness/main/game-checks/everyday.py) has scenes for any mod: standing still, the inventory open, building, and monsters around. Download it, or write scenes for what your mod does.

### Several Players

Up to four hidden games can play together on your one computer and Steam account, with or without a dedicated server:

```bash
devharness --profile Dev start BetterChatting --players 2 --server
devharness press Enter --player Second
```

Each can have its own mods, so you can test your mod with players who don't have it.
Anything in a mod that talks to Steam or PlayFab about players, such as crossplay, can't be tested this way.

### With Claude Code

The [`devharness` skill](https://github.com/javidahmed64592/Valheim-DevHarness/tree/main/claude/skills/devharness) teaches Claude Code to test your mods with this. Put it in your skills folder:

```bash
mkdir -p ~/.claude/skills/devharness
curl -fLo ~/.claude/skills/devharness/SKILL.md https://raw.githubusercontent.com/javidahmed64592/Valheim-DevHarness/main/claude/skills/devharness/SKILL.md
```

## Your Own Game Is Safe

A session has its own mods, settings, worlds and characters, in `~/.local/share/devharness`.
The mod turns Steam Cloud and achievements off, and checks that saves go to the session's folder before anything is loaded. If that fails, it closes the game.
Steam itself still sees you playing Valheim, so your playtime goes up.

Commands are only accepted from your own computer, with a secret that is new for every session.

## Compatibility

- Only the profile you test with needs this mod.
- Worlds and characters in Steam Cloud can't be used. Move a world to local in the game's Manage Saves screen to test with a copy of it.

## Uninstalling

Nothing is saved to your own worlds or characters. Remove the runner with `uv tool uninstall valheim-devharness`, and the last session by deleting `~/.local/share/devharness`.

## License

This project is licensed under the MIT License - see the [LICENSE](https://github.com/javidahmed64592/Valheim-DevHarness/blob/main/LICENSE) file for details.
