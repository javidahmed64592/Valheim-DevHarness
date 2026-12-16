# Dev Harness: Design

What the harness is meant to be, how its two parts fit together, and what was decided on the way. How to use it is in the [guide](https://javidahmed64592.github.io/Valheim-DevHarness/), and how each part works in detail is in the comments of its class.

## Aim

A change to a mod should be proven in the real game before anyone plays it: a script or an AI agent starts Valheim, plays it as a player would, and says what happened. It runs out of sight while you use the computer, and can't touch your own characters and worlds.

Testing that has a right answer belongs here. Balance, animations and how things look are still judged by a person.

## How It Works

1. **The runner** (`runner/`, Python) makes a session folder with its own mods, settings and saves, and starts the game in it with `gamescope --backend headless`, which draws without a window.
2. **The mod** (C#) checks that it's really kept apart (`Session/Isolation.cs`), loads the world (`WorldStarter`) and answers commands (`Remote/`). Without the runner's environment variables it does nothing.
3. **Commands** are lines of JSON to a port on this computer only, with a secret that is new for every session. They run one by one on the game's main thread.
4. **Keys and clicks** are real: `xdotool` sends them to the hidden display.
5. **Checks and measurements** are Python files that use `runner/valheim_devharness/game.py`.

### Why It Works Like This

- **Real key presses:** mods read keys in two ways, through the game's `ZInput` and Unity's older `Input`. Faking a press inside the game would have to fool both, and would skip what the test is about.
- **Own connection between players:** every game on one computer uses the same Steam account, so Steam can't connect them. `LocalPlay` and `LocalSocket` connect them directly and tell players apart by their character's name. The game has a socket class like it, but no longer finishes connecting it.
- **`XDG_CONFIG_HOME` moves the saves.** The game only reads its `-savedir` option on a dedicated server.
- **The mod loader comes from the profile**, not from the game's folder, so a stranger's profile works the same way.

## Saved Data

Nothing in your own worlds or characters. A session is in `~/.local/share/devharness`, which is emptied at each start and stays after `stop` to look at.

## Decisions

- **It never starts beside a Valheim that is already open**, and never closes one it didn't start.
- **If keeping it apart fails, the game closes** before anything is loaded.
- **Characters are always new, and worlds are copies.** Characters in Steam Cloud can't be reached at all.
- **One session at a time**, with up to four games in it.
- **Linux only**, as `gamescope` is.
- **A check fails when anything logs an error while it runs**, even if what it looked for happened.
- **A new build is tested from where it was built** (`bin/Release`, or `--use`), so testing doesn't touch the profile.
- **The runner is an ordinary Python project in a subfolder.** CI moves it to the root first, because the shared Python actions only work there.

## Good to Know

- `gamescope` crashes as it closes, after the game has ended. That's harmless.
- The same build differs by 0.02 to 0.1 ms per frame between two starts. `measure` starts the game several times and says when a difference is clear.
- The game's release build can't report memory per frame, so `Measurement` reads the total, which grows in steps of 4 kB and averages out.
- A Harmony finalizer that asks for `__originalMethod` costs about 240 ns per call, and 0.2 ns without it.
