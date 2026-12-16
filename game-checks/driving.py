"""DevHarness itself: keys, mouse, windows and the world commands do in the game what they say.

Run it in runner/ with `uv run devharness --profile Dev check ../game-checks/driving.py`.
"""

import time

start = {}


def before_each(game):
    """Start in daylight, with no window open, where the character arrived and looking the same way."""
    game.console("tod 0.5")
    game.console("env Clear")
    game.cheat("god", True)
    if not game.state()["takesInput"]:
        game.press("Escape")
    game.wait_until(lambda: game.state()["takesInput"], "the character to take input")
    if not start:
        start.update(game.state())
    game.move(start["position"])
    ahead = [a + 20 * b for a, b in zip(start["position"], start["forward"], strict=True)]
    game.look_at(ahead)
    game.press("W")


def distance(a, b):
    """Return how far two positions are apart."""
    return sum((x - y) ** 2 for x, y in zip(a, b, strict=True)) ** 0.5


def check_walking(game):
    """Holding W walks, and letting go stops."""
    here = game.state()["position"]
    game.press("W", seconds=1)
    time.sleep(0.5)
    walked = game.state()["position"]
    time.sleep(0.5)
    game.expect(1 < distance(here, walked) < 6, f"it should walk a few metres, not {distance(here, walked):.1f}")
    game.expect(distance(walked, game.state()["position"]) < 0.2, "it should stand still again")


def check_mouse_turns(game):
    """Moving the mouse turns the camera, and the character when it walks."""
    game.press("W", seconds=0.5)
    before = game.state()["forward"]
    game.controls.turn(right=400, down=0)
    game.press("W", seconds=0.5)
    game.expect(distance(before, game.state()["forward"]) > 0.2, "it should look another way")


def check_windows(game):
    """Tab opens the inventory, its buttons can be clicked, and Escape closes it."""
    game.press("Tab")
    game.wait_until(lambda: not game.state()["takesInput"], "the inventory to open")
    game.click_on("Info/Skills")
    game.wait_until(lambda: "Skills" in [text["text"] for text in game.windows()["texts"]], "the skills to show")
    game.press("Escape")
    game.press("Escape")
    game.wait_until(lambda: game.state()["takesInput"], "the windows to close")


def check_typing(game):
    """Text can be typed into the chat, with capitals and symbols."""
    game.press("Enter")
    game.wait_until(lambda: not game.state()["takesInput"], "the chat to open")
    game.controls.type("Hello, World? 100%")
    game.press("Enter")
    game.wait_until(
        lambda: any("Hello, World? 100%" in text["text"] for text in game.windows()["texts"]), "the message to show"
    )


def check_modifiers(game):
    """Left Shift runs: it covers more ground than walking."""
    here = game.state()["position"]
    game.press("W", seconds=1)
    walked = distance(here, game.state()["position"])
    time.sleep(0.5)
    game.move(here)
    time.sleep(0.5)
    with game.controls.held("Shift"):
        game.press("W", seconds=1)
    ran = distance(here, game.state()["position"])
    game.expect(ran > walked * 1.2, f"it ran {ran:.1f} m and walked {walked:.1f} m")


def check_things(game):
    """Things can be made, found, aimed at, changed and removed."""
    boar = game.spawn("Boar", level=2, tamed=True, distance=4)
    game.expect(boar["level"] == 2 and boar["tamed"], "it should be a tame with one star")
    game.stand_by(boar)
    game.expect("Boar" in game.state()["hover"]["text"], "its hover text should show")
    game.save_on(boar, "devharness_test", "string", "yes")
    saved = game.saved(boar, devharness_test="string", devharness_missing="int")
    game.expect(saved == {"devharness_test": "yes", "devharness_missing": None}, f"it read {saved}")
    game.remove(boar)
    game.wait_until(lambda: not game.exists(boar), "it to be gone")


def check_items(game):
    """Items can be given and equipped, and a piece picked to build."""

    def wood():
        return sum(item["count"] for item in game.state()["inventory"] if item["prefab"] == "Wood")

    before = wood()
    game.give("Wood", count=20)
    game.expect(wood() == before + 20, f"there should be {before + 20} wood, not {wood()}")
    club = game.give("Club", equip=True)
    game.expect(club["equipped"], "the club should be in hand")
    game.give("Hammer", equip=True)
    game.wait_until(lambda: game.state()["piece"], "the hammer to be in hand")
    game.console("nocost on")
    game.select("wood_floor")
    game.expect(game.state()["piece"] == "wood_floor", "the floor should be picked")
    game.console("nocost off")


def check_measuring(game):
    """The game can be measured, again and again, and runs on as before."""
    for _ in range(2):
        measured = game.measure(seconds=1)
        game.expect(measured.frames > 20, f"it should have had more than {measured.frames} frames in a second")
        game.expect(0 < measured.typical <= measured.slow <= measured.worst, f"its frames took {measured}")
        game.expect(not measured.untimed, f"these couldn't be timed: {measured.untimed}")
    check_walking(game)
