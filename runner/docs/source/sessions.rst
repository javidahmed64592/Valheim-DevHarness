Sessions
========

A session is Valheim running hidden, with its own mods, settings, worlds and characters. There's one at a time, and it keeps running until you stop it.

Installing
----------

You need Linux, Steam running, Valheim, `gamescope <https://github.com/ValveSoftware/gamescope>`_, ``xdotool`` and `uv <https://docs.astral.sh/uv/>`_.

#. With r2modman, make a profile with BepInEx, DevHarness and the mods you want to test.
#. Install the runner:

   .. code-block:: sh

      uv tool install "git+https://github.com/javidahmed64592/Valheim-DevHarness#subdirectory=runner"

Update both together: the mod in r2modman, and the runner with ``uv tool upgrade valheim-devharness``.

Starting and Stopping
---------------------

.. code-block:: sh

   devharness --profile Dev start BetterHoe --world MyWorld
   devharness status
   devharness stop

``start`` returns once the character is in the world, after about half a minute, and prints which mods and versions are loaded. Close your own Valheim first: the runner won't start a second one.

- ``--profile`` is the r2modman profile to copy mods from. Only the mods you name and the ones they depend on are loaded. The profile itself isn't changed.
- ``--world`` plays a copy of one of your local worlds. Without it, or with a name you don't have, the world is new, always with the same seed. Worlds in Steam Cloud can't be used: move one to local in the game's Manage Saves screen first.
- ``--set "author.mod:Section:Name=Value"`` changes a setting, named as in the mod's ``.cfg`` file. The others have their defaults, not your profile's values.
- ``--use path/to/MyMod.dll`` tests that build in place of the one in the profile, so you don't have to install it first. The mod has to be in the profile, with a DLL of the same name.
- ``--size 1920x1080`` changes the size of the hidden display.

The character is always new. Each ``start`` throws the last session's world, character and settings away.

Playing
-------

.. code-block:: sh

   devharness press Alt+H                    # or hold it: press W --seconds 2
   devharness console spawn Boar 2           # any console command, cheats included
   devharness screenshot picture.png
   devharness send find '{"prefab": "Boar"}'
   devharness log                            # where the BepInEx log is

Keys and clicks go to the hidden display only, so mods see a real keyboard and mouse while you keep using yours.

``send`` runs one of the mod's own commands and prints its answer as JSON:

.. list-table::
   :header-rows: 1
   :widths: 25 75

   * - Command
     - What it does
   * - ``state``
     - The character: health, position, inventory, what the crosshair is on, time and weather
   * - ``find``, ``thing``
     - Things nearby by ``prefab`` and ``radius``, or one by ``id``
   * - ``spawn``, ``remove``
     - Make a ``prefab`` (with ``distance`` or ``position``, ``level``, ``tamed``), or take one away by ``id``
   * - ``read``, ``write``
     - Values saved on a thing: ``{"id": ..., "fields": {"level": "int"}}``, or one ``name``, ``kind`` and ``value``
   * - ``give``
     - Put an ``item`` in the inventory (``count``, ``quality``, ``equip``)
   * - ``select``
     - Pick the ``piece`` that the hammer or other tool in hand places
   * - ``look``, ``move``
     - Turn the camera to an ``id`` or ``position``; put the character at a ``position`` nearby
   * - ``windows``
     - The texts on the screen with where their letters are, and the buttons with where to click them
   * - ``events``
     - Messages and hits ``since`` a number, which ``state`` gives as ``lastEvent``

Folders
-------

The runner finds Steam's and r2modman's usual folders. Set these environment variables if yours are elsewhere, such as with another mod manager:

.. list-table::
   :header-rows: 1
   :widths: 35 65

   * - Variable
     - Folder
   * - ``DEVHARNESS_PROFILE_DIR``
     - The profile, with ``BepInEx`` and ``doorstop_libs`` in it. It's used in place of ``--profile``.
   * - ``DEVHARNESS_GAME_DIR``
     - The game, with ``valheim.x86_64``
   * - ``DEVHARNESS_SERVER_DIR``
     - The dedicated server, with ``valheim_server.x86_64``
   * - ``DEVHARNESS_WORLDS_DIR``
     - Your local worlds, which are only read
   * - ``DEVHARNESS_HOME_DIR``
     - Where sessions are kept, ``~/.local/share/devharness`` unless set
