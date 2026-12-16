Several Players
===============

Up to four hidden games can play together on your one computer and Steam account:

.. code-block:: sh

   devharness --profile Dev start BetterChatting --players 2            # Second joins Harness's world
   devharness --profile Dev start BetterChatting --players 2 --server   # both join a dedicated server
   devharness press Enter --player Second
   devharness console skiptime 300 --player Server

The players are called Harness, Second, Third and Fourth. Commands go to Harness unless you name another with ``--player``. The dedicated server takes commands, but has no character, keys or picture. It uses the profile's BepInEx, so it doesn't need its own.

In a file of checks, ``PLAYERS`` and ``SERVER`` ask for them, and a check names the ones it needs:

.. code-block:: python

   MODS = ["BetterChatting"]
   PLAYERS = 3
   SERVER = True
   MODS_OF = {"Third": [], "Server": []}  # these two play without the mod


   def check_whisper(game, second, third):
       """Only the player it's for gets a whisper."""

- Commands that change the world, such as ``skiptime``, only work in the game whose world it is: the server's, or else Harness's.
- What one player does takes a moment to reach the others, so use ``wait_until`` on the other side.
- The games are connected directly, not through Steam, and only on your computer. Your friends don't see a game to join.
- Each player has an identity of its own, such as ``DevHarness_Second``, in place of your Steam ID. Anything in a mod that talks to Steam or PlayFab about players, such as crossplay, can't be tested this way.
