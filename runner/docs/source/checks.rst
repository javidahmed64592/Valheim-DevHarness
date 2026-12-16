Checks
======

A file of checks is Python. Every function called ``check_...`` gets a :class:`~valheim_devharness.game.Game` to play, and fails when it raises:

.. code-block:: python

   MODS = ["BondedCompanion"]


   def before_each(game):
       game.console("tod 0.5")
       game.console("env Clear")
       game.cheat("god", True)


   def check_bonding(game):
       """H bonds a tame boar."""
       boar = game.spawn("Boar", tamed=True)
       game.stand_by(boar)
       since = game.now()
       game.press("H")
       game.wait_for_message("is now your companion", since)
       game.expect(game.exists(boar), "the boar should still be there")

.. code-block:: sh

   devharness --profile Dev check checks.py                  # every check in the file
   devharness --profile Dev check checks.py --only bonding   # those with this in their name
   devharness --profile Dev check checks.py --use bin/Release/MyMod.dll

It uses the running session if that has the same mods and settings. If none is running, it starts one and stops it afterwards; ``--keep`` leaves it open.

It prints ``PASS`` or ``FAIL`` for each check with the first line of its docstring, and saves ``report.json`` and a picture of each failure, in the session's folder or in ``--output``. The exit code is 1 if any failed. A check also fails when anything logs an error while it runs.

At the top of the file you can say what to start with:

.. list-table::
   :header-rows: 1
   :widths: 25 75

   * - Name
     - What it is
   * - ``MODS``
     - The mods to load. What they depend on comes along.
   * - ``SETTINGS``
     - Settings to change: ``{"author.mod": {"Section": {"Name": 5}}}``
   * - ``WORLD``
     - The world to play a copy of
   * - ``PLAYERS``, ``SERVER``, ``MODS_OF``
     - See :doc:`players`

``before_each(game)`` runs before every check.

Writing Checks That Hold Up
---------------------------

- **Wait, don't sleep.** ``game.wait_until`` asks again and again until something is true, and says what it waited for if that never happens.
- **Make sure it can fail.** Run the check once with the feature turned off, or with the last release through ``--use``. If it still passes, it doesn't test anything.
- **Prove that something happened before checking that it did no harm.** To check that a hit does no damage, first wait for the hit: ``game.events(since, "hit")``.
- **Clean up at the start.** Checks share one world, and a failed one leaves things behind. Remove them in ``before_each``.
- **Make the world quiet:** ``tod 0.5`` and ``env Clear`` for daylight, ``god`` and ``ghost`` with ``game.cheat`` so nothing kills or notices the character.
- **Test on open ground.** A new world starts among the start stones, where buildings collapse. In it, ``goto -283 283`` is flat and open. Wait until the position stays the same: the character hangs in the air for a moment.
- **Look at the pictures.** ``game.screenshot`` shows whether the scene is what you think it is.
- The character picks up what drops near it, and the camera decides what keys act on: use ``game.look_at`` or ``game.stand_by`` first.

`driving.py <https://github.com/javidahmed64592/Valheim-DevHarness/blob/main/game-checks/driving.py>`_ checks the harness itself and uses most of what there is. `butchers_knife.py <https://github.com/javidahmed64592/Valheim-BondedCompanion/blob/main/game-checks/butchers_knife.py>`_ checks a feature of a mod.
