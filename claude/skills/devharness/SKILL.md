---
name: devharness
description: Test a Valheim mod in the real game with DevHarness - start Valheim hidden, press keys, run console commands, take screenshots, write and run check files, play with several players, and measure what a mod costs per frame. Use to prove a feature or bug fix works in the game, to reproduce a player's bug report, to take pictures for a pull request, or when asked about a mod's performance.
---

# Test mods in the real game

`devharness` runs Valheim on a hidden, muted display with throwaway characters, worlds and settings. The guide is at https://javidahmed64592.github.io/Valheim-DevHarness/, and `devharness <command> --help` lists every option.

If the command is missing: `uv tool install "git+https://github.com/javidahmed64592/Valheim-DevHarness#subdirectory=runner"`, and the DevHarness mod has to be in the r2modman profile.

## Before starting the game

- **Ask the user before the first start in a conversation**, unless they've already agreed: it uses their graphics card and Steam account. After a yes, start and stop it as often as needed.
- **Never close a Valheim you didn't start.** The runner refuses to start while one is open. If `devharness status` shows no session, it's the user's own game: ask them.
- Steam has to be running. If it isn't, ask the user to start it.
- `--profile` is the r2modman profile the mods come from. Use the one the user develops with; ask if you don't know it.
- Build the mod first and test that build with `--use bin/Release/MyMod.dll`, so nothing has to be installed.

## Pick the way

**To look at something once**, start a session and play:

```bash
devharness --profile Dev start MyMod --use bin/Release/MyMod.dll   # 30-40 s; --world, --set "guid:Section:Name=Value"
devharness console spawn Boar 2
devharness press Alt+H          # hold it with --seconds 2
devharness send state           # also find, windows, events; see the guide for all
devharness screenshot /abs/path/picture.png
devharness log                  # where the BepInEx log is
devharness stop
```

**To prove that something works**, write checks, in the mod's `game-checks/` folder if they're worth keeping:

```python
"""What these checks are about.

    devharness --profile Dev check game-checks/bonding.py
"""

MODS = ["MyMod"]


def before_each(game):
    """Start in daylight, unnoticed, without what an earlier check left."""
    game.console("tod 0.5")
    game.console("env Clear")
    game.cheat("god", True)
    game.cheat("ghost", True)
    for boar in game.find("Boar", radius=60):
        game.remove(boar)


def check_bonding(game):
    """H bonds a tame boar."""
    boar = game.spawn("Boar", tamed=True)
    game.stand_by(boar)
    since = game.now()
    game.press("H")
    game.wait_for_message("is now your companion", since)
```

```bash
devharness --profile Dev check game-checks/bonding.py --use bin/Release/MyMod.dll   # --only <name>, --keep
```

Everything `game` can do is in the [`Game` class](https://github.com/javidahmed64592/Valheim-DevHarness/blob/main/runner/valheim_devharness/game.py). For keys held during something else, typing and the mouse, use `game.controls`.

**To test multiplayer**, set `PLAYERS = 2` (up to 4) and `SERVER = True` for a dedicated server, and name the players a check needs: `def check_chat(game, second, server)`. `MODS_OF = {"Second": [], "Server": []}` gives some of them other mods. On the command line it's `--players 2 --server`, then `--player Second`.

**To see what a mod costs**, measure it. Comparing four scenes takes 6 to 9 minutes; don't build or test anything meanwhile:

```bash
devharness --profile Dev measure everyday.py --mod MyMod                          # what each method takes
devharness --profile Dev measure everyday.py --mod MyMod --against none           # or an old DLL, or a setting
```

`everyday.py` is in the DevHarness repository's `game-checks/`. For what your mod does, write functions called `scene_...` that bring the situation about. Report a difference only if it's called clear, and confirm one that matters with `--rounds 3`.

## Make it prove something

- **See the check fail once:** run it on the old build with `--use`, or with the feature turned off with `--set`. A check that can't fail proves nothing.
- **Prove the cause happened** before saying there was no effect: wait for `game.events(since, "hit")` before claiming a hit did no damage.
- **Use `game.wait_until`, not `time.sleep`.** A multiplayer change takes a moment to reach the others.
- **Look at every screenshot you take,** and at one of each scene you measure. Wrong tool in hand, night, a pop-up or a tree in front are common, and the numbers or the claim are then about something else.
- A new world starts among the start stones, where buildings collapse. `goto -283 283` is flat and open there; wait until the position stays the same before going on.
- Keys act on what the crosshair is on, so call `game.stand_by(thing)` or `game.look_at(thing)` first.
- For a before and after, run the same file on both builds.

## When it fails

Read the problem, then the picture it names, then the log. A check also fails when anything logs an error meanwhile; the report says which mod did. If the start runs out of time, look at `~/.local/share/devharness/session/<player>/run/display.log`.

What can't be tested here: crossplay and anything else that asks Steam or PlayFab about players, and whether something looks or feels right. Take pictures of the latter and leave the verdict to the user.

Finish with `devharness stop`, and say what was tested, on which build, and what wasn't.
