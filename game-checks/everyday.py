"""Everyday situations to measure any mod in, such as standing still, building and fighting.

Run it in runner/ to see what a mod takes of a frame, or what it changes compared with the game without it:
    uv run devharness --profile Dev measure ../game-checks/everyday.py --mod BetterHammer
    uv run devharness --profile Dev measure ../game-checks/everyday.py --mod BetterHammer --against none
"""

import math
import time

from valheim_devharness.game import plain

# Flat, open ground in the test world.
SITE = (-283, 283)
GREYLINGS = 10
ITEMS = ("Hammer", "Wood", "Stone", "Resin", "Flint", "LeatherScraps")


def before_each(game):
    """Start at noon in clear weather on open ground, unnoticed, with empty hands and nothing on the screen."""
    game.console("tod 0.5")
    game.console("env Clear")
    game.cheat("god", True)
    game.cheat("ghost", True)
    if not game.state()["takesInput"]:
        game.press("Escape")
    game.wait_until(lambda: game.state()["takesInput"], "the windows to close")
    if math.dist(game.state()["position"][::2], SITE) > 5:
        for item in ITEMS:
            game.give(item, count=1 if item == "Hammer" else 20)
        game.console(f"goto {SITE[0]} {SITE[1]}")
        game.wait_until(lambda: arrived(game), "the character to arrive", timeout=60)
        # What was loaded for the place it came from goes, and this one's trees and grass come.
        time.sleep(10)
        game.wait_until(lambda: not tells_news(game), "the news about the new items to be over", timeout=120)
    game.look_at([a + b for a, b in zip(game.state()["position"], (2, 0, 0), strict=True)])
    hold_hammer(game, False)


def tells_news(game):
    """Whether there's still something on the screen about new materials, recipes or pieces."""
    return any(plain(text["text"]).startswith("New ") for text in game.windows()["texts"])


def hold_hammer(game, wanted):
    """Have the hammer in hand or not, with its key on the hotbar."""
    hammer = next(item for item in game.state()["inventory"] if item["prefab"] == "Hammer")
    if hammer["equipped"] != wanted:
        game.press(str(hammer["slot"][0] + 1))
    game.wait_until(lambda: bool(game.state()["piece"]) == wanted, f"the hammer to be {'in hand' if wanted else 'away'}")


def arrived(game):
    """Whether the character is standing still at the site, after the teleport."""
    before = game.state()["position"]
    time.sleep(0.5)
    after = game.state()["position"]
    return math.dist(after[::2], SITE) < 5 and math.dist(before, after) < 0.01 and after[1] > 31


def scene_standing(_):
    """Standing still in the open."""


def scene_inventory(game):
    """The inventory open, with a few things in it."""
    game.press("Tab")
    game.wait_until(lambda: not game.state()["takesInput"], "the inventory to open")
    time.sleep(1)


def scene_building(game):
    """A hammer in hand, with a workbench to place in front."""
    hold_hammer(game, True)
    game.select("piece_workbench")
    time.sleep(1)


def scene_monsters(game):
    """Ten greylings around, which don't notice the character."""
    x, y, z = game.state()["position"]
    for _ in range(GREYLINGS - len(game.find("Greyling"))):
        angle = len(game.find("Greyling")) * 2 * math.pi / GREYLINGS
        game.spawn("Greyling", position=[x + 8 * math.cos(angle), y + 1, z + 8 * math.sin(angle)])
