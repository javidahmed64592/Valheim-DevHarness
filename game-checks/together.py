"""DevHarness itself: two sessions play in one world, the first one's.

Run it in runner/ with `uv run devharness --profile Dev check ../game-checks/together.py`. For a dedicated server,
see Valheim-BetterChatting's game-checks/chat.py.
"""

PLAYERS = 2


def other_player(player):
    """Return the other player's character, as a player sees it."""
    return next((thing for thing in player.find("Player") if thing["id"] != player.state()["id"]), None)


def check_they_see_each_other(game, second):
    """Each one has the other's character next to them, under its own name."""
    for player, name in ((game, "Second"), (second, "Harness")):
        there = player.wait_until(lambda player=player: other_player(player), f"{player.name} to see another")
        player.expect(there["name"] == name, f"{player.name} should see {name}, not {there['name']}")
        player.expect(sorted(player.send("status")["players"]) == ["Harness", "Second"], "both should be in the list")


def check_walking_shows(game, second):
    """One player's steps are seen by the other."""
    before = other_player(game)["position"]
    second.press("W", seconds=1.5)

    def walked():
        now = other_player(game)["position"]
        return sum((a - b) ** 2 for a, b in zip(now, before, strict=True)) > 1

    game.wait_until(walked, "Second to walk")


def check_things_are_shared(game, second):
    """What one player makes, changes and removes is so for the other too."""
    boar = game.spawn("Boar", tamed=True, distance=4)
    game.save_on(boar, "devharness_test", "string", "from the host")
    second.wait_until(lambda: second.exists(boar), "the boar to be there")
    second.wait_until(
        lambda: second.saved(boar, devharness_test="string")["devharness_test"] == "from the host", "what's saved on it"
    )
    game.remove(boar)
    second.wait_until(lambda: not second.exists(boar), "it to be gone")


def check_chat_says_who(game, second):
    """The game tells the players apart, so a shout has the right name."""
    second.press("Enter")
    second.wait_until(lambda: not second.state()["takesInput"], "the chat to open")
    second.controls.type("/s anyone there")
    second.press("Enter")
    game.wait_until(
        lambda: any(
            "Second</color>" in line and "ANYONE THERE" in line
            for text in game.windows()["texts"]
            for line in text["text"].splitlines()
        ),
        "Second's shout",
    )


def check_time_is_the_hosts(game, second):
    """Commands that change the world work in the host's game, and the guest follows."""
    before = second.state()["time"]
    game.console("skiptime 300")
    second.wait_until(lambda: abs(second.state()["time"] - before) > 0.1, "the guest's time to move on")
