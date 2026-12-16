Measuring
=========

``measure`` shows how long frames take, how much memory they use up, and what each mod and each of its methods takes of them:

.. code-block:: sh

   devharness --profile Dev measure everyday.py --mod BetterHammer                  # what it takes
   devharness --profile Dev measure everyday.py --mod BetterHammer --against none   # what changes with it
   devharness --profile Dev measure everyday.py --mod BetterHammer --against old/BetterHammer.dll
   devharness measure                                                               # the running session as it is

`everyday.py <https://raw.githubusercontent.com/javidahmed64592/Valheim-DevHarness/main/game-checks/everyday.py>`_ has scenes for any mod: standing still, the inventory open, building, and monsters around. Write your own for what your mod does: functions called ``scene_...`` in a file like the :doc:`checks'<checks>`, which bring a situation about and return. Look at a screenshot of a scene before you trust its numbers.

.. code-block:: text

   A hammer in hand, with a workbench to place in front.
     frame    2.76 -> 3.06 ms typically (+0.30, a clear difference: rounds of the same build differ by up to 0.11)
     mods         0.6 µs ->    80.6 µs a frame
                  0.0 µs ->    56.2 µs  Better Hammer
                  0.6 µs ->    24.5 µs  Jotunn

The frame rate isn't limited while measuring, so a frame takes as long as the work in it. For comparison, a game at 60 FPS has 16.7 ms for each frame.

Comparing
---------

``--against`` takes ``none``, another build, or a setting such as ``"author.mod:Section:Name=Value"``. It starts the game twice for each side, in turns, and takes 6 to 9 minutes for the four everyday scenes. Don't build or run anything heavy meanwhile.

About one in fifteen differences it then calls clear is chance, so look again with ``--rounds 3`` when it matters.

What's Timed
------------

Harmony patches, what transpilers call, ``Update``, ``LateUpdate``, ``FixedUpdate``, ``OnGUI`` and coroutines. A method's time doesn't include other timed methods it calls.

What Harmony itself adds, and what a mod makes the game do, such as draw more, only shows in the frames.

In a Check
----------

:meth:`game.measure() <valheim_devharness.game.Game.measure>` returns the same, so a check can keep a mod fast:

.. code-block:: python

   game.expect(game.measure().mod("BetterHammer") < 0.1, "it should take less than 0.1 ms a frame")
