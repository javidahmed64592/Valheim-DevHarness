When Something Goes Wrong
=========================

``devharness log`` prints where each game's BepInEx log is. It stays until the next ``start``. What the hidden display and the game itself print is in ``~/.local/share/devharness/session/<player>/run/display.log``.

**The start runs out of time.** Is Steam running and logged in? Without it, ``display.log`` says ``did not locate a running instance of Steam``. A big world or many mods can need more than the usual 300 seconds: use ``--timeout``.

**Valheim is already running.** Close your own game. If it's a session, ``devharness stop`` ends it.

**A mod isn't in the profile.** Mods are named as on Thunderstore, such as ``BetterHoe``. Mods turned off in r2modman don't load.

**A key does nothing.** The camera or an open window may be in the way. Take a screenshot, and see whether ``devharness send state`` says ``"takesInput": true``.

**There's no command with that name.** The mod and the runner are from different versions. Update both.

**The display says it crashed.** gamescope often crashes as it closes, after the game has ended. That's harmless.
