[![CI](https://img.shields.io/github/actions/workflow/status/javidahmed64592/valheim-devharness/ci.yml?branch=main&style=flat-square&label=CI&logo=github)](https://github.com/javidahmed64592/valheim-devharness/actions/workflows/ci.yml)
[![Package](https://img.shields.io/github/actions/workflow/status/javidahmed64592/valheim-devharness/package.yml?branch=main&style=flat-square&label=Package&logo=github)](https://github.com/javidahmed64592/valheim-devharness/actions/workflows/package.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

# DevHarness

Lets scripts and AI agents test your mods in the real game: starts Valheim hidden in a throwaway test world, drives it and reports back. Does nothing in normal play.

There are two parts:

- **The mod** loads the test world and answers commands. It only wakes up when the runner starts the game. With it installed in a normal profile, nothing happens.
- **The runner**, in [`runner/`](https://github.com/javidahmed64592/Valheim-DevHarness/tree/main/runner), starts the game on a hidden display, plays it with real key presses, and reports which of your checks passed.

## What You Need

- Linux with Steam running, and Valheim installed. Don't have Valheim open yourself: the runner won't start a second one.
- An [r2modman](https://thunderstore.io/c/valheim/p/ebkr/r2modman/) profile with BepInEx and the mods you want to test.
- For tests on a dedicated server: Valheim dedicated server from Steam, with BepInEx installed in its folder.
- [gamescope](https://github.com/ValveSoftware/gamescope) for the hidden display, `xdotool` for the keys and mouse, and [uv](https://docs.astral.sh/uv/) to run the runner.

Other systems aren't supported.

## Using It

Build the mod once with `dotnet build -c Release`, then in `runner/`:

```bash
uv run devharness --profile Dev start BetterHoe --world Dedicated   # returns once the character is in the world
uv run devharness screenshot picture.png
uv run devharness status                                            # where it is and which mods are loaded, as JSON
uv run devharness log                                               # where the BepInEx logs are
uv run devharness stop
```

- `start` loads only the mods you name and the ones they depend on, with default settings. Change one with `--set "author.mod:Section:Name=Value"`.
- `--world` plays a copy of one of your local worlds. Without it, or with a name you don't have, the world is new, always with the same seed.
- The character is always new. Each `start` throws the last session's world, character and settings away.
- The game is muted, and keeps running until `stop`.

- `--use path/to/MyMod.dll` tests that build in place of the one in the profile, so you don't have to install it first.

### Playing

```bash
uv run devharness press Alt+H                                   # or hold it: press W --seconds 2
uv run devharness console spawn Boar 2                          # any console command; cheats are on
uv run devharness send state                                    # health, position, inventory, what it looks at
uv run devharness send find '{"prefab": "Boar", "radius": 20}'  # things nearby, with their ids
```

Keys and clicks go to the hidden display only, so mods see a real keyboard and mouse while you keep using yours.

| `send` | What it does |
| ------ | ------------ |
| `state` | The character: health, position, inventory, what the crosshair is on, time and weather |
| `find`, `thing` | Things nearby by `prefab` and `radius`, or one by `id` |
| `spawn`, `remove` | Make a `prefab` (with `distance` or `position`, `level`, `tamed`), or take one away by `id` |
| `read`, `write` | Values saved on a thing: `{"id": ..., "fields": {"level": "int"}}`, or one `name`, `kind` and `value` |
| `give` | Put an `item` in the inventory (`count`, `quality`, `equip`) |
| `look`, `move` | Turn the camera to an `id` or `position`; put the character at a `position` nearby |
| `windows` | The texts on the screen with where their letters are, and the buttons with where to click them |
| `events` | Messages and hits `since` a number, which `state` gives as `lastEvent` |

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
uv run devharness --profile Dev check ../path/to/checks.py   # --only bonding, --keep to leave the game open
```

It starts the game if it isn't running, prints `PASS` or `FAIL` for each check, and saves a report and a picture of each failure.
A check also fails when anything logs an error while it runs.
`MODS`, `SETTINGS` and `WORLD` at the top of the file say what to start with, and `before_each(game)` runs before every check.

### Several Players

Up to four hidden games can play together on your one computer and Steam account:

```bash
uv run devharness --profile Dev start BetterChatting --players 2           # Second joins Harness's world
uv run devharness --profile Dev start BetterChatting --players 2 --server  # both join a dedicated server
uv run devharness press Enter --player Second
uv run devharness console skiptime 300 --player Server
```

The players are called Harness, Second, Third and Fourth. Commands go to Harness unless you name another with `--player`.
In a file of checks, `PLAYERS` and `SERVER` ask for them, and a check names the ones it needs:

```python
MODS = ["BetterChatting"]
PLAYERS = 3
SERVER = True
MODS_OF = {"Third": [], "Server": []}  # these two play without the mod

def check_whisper(game, second, third):
    """Only the player it's for gets a whisper."""
```

- The games are connected directly, not through Steam, and only on your computer. Your friends don't see a game to join.
- Each player has an identity of its own, such as `DevHarness_Second`, in place of your Steam ID.
- Anything in a mod that talks to Steam or PlayFab about players, such as crossplay, can't be tested this way.

## Your Own Game Is Safe

A session has its own mods, settings, worlds and characters, in `~/.local/share/devharness`.
The mod turns Steam Cloud and achievements off, and checks that saves go to the session's folder before anything is loaded. If that fails, it closes the game.
Steam itself still sees you playing Valheim, so your playtime goes up.

Commands are only accepted from your own computer, with a secret that is new for every session.

## Compatibility

- Only the runner's own profile matters: your other profiles don't need this mod.
- Worlds and characters in Steam Cloud can't be used. Move a world to local in the game's Manage Saves screen to test with a copy of it.

## Uninstalling

Nothing is saved to your own worlds or characters. Delete `~/.local/share/devharness` to remove the last session.

## License

This project is licensed under the MIT License - see the [LICENSE](https://github.com/javidahmed64592/Valheim-DevHarness/blob/main/LICENSE) file for details.
