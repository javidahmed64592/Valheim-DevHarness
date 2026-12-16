"""Measures how long the game's frames take, how much memory they use up, and what each mod's methods take of it."""

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from statistics import fmean, median
from typing import Any

from valheim_devharness.places import HarnessError

Send = Callable[..., Any]

SETTLE = 0.6
"""Seconds before the mod starts to count, with a little to spare."""

MOST_PATCHED = 3
"""How many of the game's methods are named after a patch that's on several."""

LEAST_KILOBYTES = 0.05
"""Less than this would show as 0."""

LEAST_CHANGE = 0.001
"""The milliseconds the same method differs by from one start of the game to the next."""

FEW_ROUNDS = 2
"""With this few rounds, how much they differ is hardly known, so a difference has to be twice that to be clear."""


@dataclass(frozen=True)
class Method:
    """What one of a mod's methods takes of a frame, on average. What it calls in mods counts there, not here."""

    mod: str
    name: str
    role: str
    """Why the game runs it: `prefix`, `postfix`, `finalizer`, `transpiler`, `update` or `coroutine`."""

    patched: list[str]
    """The game's methods it's a patch of."""

    ms: float
    calls: float
    worst: float
    """The milliseconds in the frame it took longest in."""

    kilobytes: float


@dataclass(frozen=True)
class Measured:
    """How the game ran for a while. The frame rate isn't limited, so a frame takes as long as the work in it."""

    frames: int
    fps: float
    """Frames per second on average."""

    typical: float
    """The milliseconds of the frame in the middle, with as many longer ones as shorter ones."""

    slow: float
    """The milliseconds of a slow frame: one in a hundred takes longer."""

    worst: float
    """The milliseconds of the longest frame."""

    kilobytes: float
    """The memory used up by a frame on average, by the game and the mods."""

    collections: int
    """How often the garbage collector ran."""

    methods: list[Method] = field(default_factory=list)
    """The mods' methods that ran, the one that takes longest first."""

    untimed: dict[str, str] = field(default_factory=dict)
    """The methods that couldn't be timed, with the reason."""

    def mods(self) -> dict[str, float]:
        """Return the milliseconds each mod takes of a frame, the most first."""
        took: dict[str, float] = {}
        for method in self.methods:
            took[method.mod] = took.get(method.mod, 0) + method.ms
        return dict(sorted(took.items(), key=lambda mod: -mod[1]))

    def mod(self, name: str) -> float:
        """Return the milliseconds a mod takes of a frame, 0 if none of it ran. `BetterHoe` finds `Better Hoe`."""
        return sum(took for mod, took in self.mods().items() if _squeezed(mod) == _squeezed(name))


def measure(send: Send, seconds: float) -> Measured:
    """Measure a game for some seconds, and then its mods' methods for as long.

    It's done apart, so that timing the methods doesn't make the frames longer.
    """
    if seconds <= 0:
        msg = "It takes more than 0 seconds to measure something."
        raise HarnessError(msg)
    frames = _record(send, seconds, methods=False)
    timed = _record(send, seconds, methods=True)
    return summarise(frames, timed)


def _record(send: Send, seconds: float, *, methods: bool) -> dict[str, Any]:
    send("measure", methods=methods)
    time.sleep(SETTLE + seconds)
    return dict(send("measured"))


def summarise(frames: dict[str, Any], timed: dict[str, Any]) -> Measured:
    """Work out the averages of what the mod noted."""
    took = sorted(frames["frames"])
    count = len(timed["frames"])
    methods = [
        Method(
            mod=method["mod"],
            name=method["name"],
            role=method["role"],
            patched=method["patched"],
            ms=method["ms"] / count,
            calls=method["calls"] / count,
            worst=method["worst"],
            kilobytes=method["allocated"] / count / 1000,
        )
        for method in timed["methods"]
    ]
    return Measured(
        frames=len(took),
        fps=1000 / fmean(took),
        typical=median(took),
        slow=took[int(len(took) * 0.99)],
        worst=took[-1],
        kilobytes=frames["allocated"] / len(took) / 1000,
        collections=frames["collections"],
        methods=sorted(methods, key=lambda method: -method.ms),
        untimed=timed["untimed"],
    )


def combine(rounds: list[Measured]) -> Measured:
    """Put several rounds of the same thing together."""
    if len(rounds) == 1:
        return rounds[0]
    methods: dict[tuple[str, str], list[Method]] = {}
    for measured in rounds:
        for method in measured.methods:
            methods.setdefault((method.mod, method.name), []).append(method)

    def mean(values: list[float]) -> float:
        return sum(values) / len(rounds)

    together = [
        Method(
            mod=mod,
            name=name,
            role=same[0].role,
            patched=sorted({patched for method in same for patched in method.patched}),
            ms=mean([method.ms for method in same]),
            calls=mean([method.calls for method in same]),
            worst=max(method.worst for method in same),
            kilobytes=mean([method.kilobytes for method in same]),
        )
        for (mod, name), same in methods.items()
    ]
    return Measured(
        frames=sum(measured.frames for measured in rounds),
        fps=mean([measured.fps for measured in rounds]),
        typical=mean([measured.typical for measured in rounds]),
        slow=mean([measured.slow for measured in rounds]),
        worst=max(measured.worst for measured in rounds),
        kilobytes=mean([measured.kilobytes for measured in rounds]),
        collections=sum(measured.collections for measured in rounds),
        methods=sorted(together, key=lambda method: -method.ms),
        untimed={name: reason for measured in rounds for name, reason in measured.untimed.items()},
    )


def describe(measured: Measured, most: int = 10) -> str:
    """Return a measurement as text, with the methods that take longest."""
    typical = f"{measured.typical:.2f} ms typically, {measured.slow:.2f} ms one in a hundred"
    lines = [
        f"frame    {typical}, {measured.worst:.1f} ms at worst ({measured.fps:.0f} FPS)",
        f"memory   {measured.kilobytes:.1f} kB a frame",
        f"         {measured.collections} runs of the garbage collector in {measured.frames} frames",
        f"mods     {_micro(sum(measured.mods().values()))} a frame",
        *(f"         {_micro(took)}  {mod}" for mod, took in measured.mods().items()),
    ]
    if measured.methods:
        lines.append("methods")
    lines += [f"         {_micro(method.ms)}  {_details(method)}" for method in measured.methods[:most]]
    lines += [f"untimed  {name}: {reason}" for name, reason in measured.untimed.items()]
    return "\n".join(lines)


def compare(before: list[Measured], now: list[Measured], most: int = 10) -> str:
    """Return the differences between two builds as text, from some rounds of each.

    Frames differ from one start of the game to the next too, so how much they do between rounds of the same build
    says whether a difference means anything. A mod's own time hardly does.
    """
    old, new = combine(before), combine(now)
    longer = new.typical - old.typical
    if len(before) > 1:
        varies = max(
            max(measured.typical for measured in rounds) - min(measured.typical for measured in rounds)
            for rounds in (before, now)
        )
        # By chance, this calls about one in fifteen a clear difference when there's none.
        needed = varies * 2 if len(before) == FEW_ROUNDS else varies
        clear = "a clear difference" if abs(longer) > needed else "no clear difference"
        verdict = f"{clear}: rounds of the same build differ by up to {varies:.2f}"
    else:
        verdict = "one round of each can't tell whether that means anything"
    lines = [
        f"frame    {old.typical:.2f} -> {new.typical:.2f} ms typically ({longer:+.2f}, {verdict})",
        f"         {old.slow:.2f} -> {new.slow:.2f} ms one in a hundred",
        f"         {old.worst:.1f} -> {new.worst:.1f} ms at worst",
        f"memory   {old.kilobytes:.1f} -> {new.kilobytes:.1f} kB a frame",
        f"         {old.collections} -> {new.collections} runs of the garbage collector",
        f"mods     {_change(sum(old.mods().values()), sum(new.mods().values()))} a frame",
        *(f"         {_change(old.mod(mod), new.mod(mod))}  {mod}" for mod in {**new.mods(), **old.mods()}),
    ]

    was = {(method.mod, method.name): method for method in old.methods}
    are = {(method.mod, method.name): method for method in new.methods}
    changes = [
        (was[key].ms if key in was else 0, are[key].ms if key in are else 0, are.get(key) or was[key])
        for key in {**are, **was}
    ]
    changes = [change for change in changes if abs(change[1] - change[0]) >= LEAST_CHANGE]
    changes.sort(key=lambda change: -abs(change[1] - change[0]))
    if changes:
        lines.append("methods that changed most")
    lines += [f"         {_change(old_ms, new_ms)}  {_details(method)}" for old_ms, new_ms, method in changes[:most]]
    lines += [f"untimed  {name}: {reason}" for name, reason in new.untimed.items()]
    return "\n".join(lines)


def _details(method: Method) -> str:
    """Return a method's name with why and how often it runs."""
    shown = method.patched[:MOST_PATCHED]
    of = f" of {', '.join(shown)}" if shown else ""
    more = f" and {len(method.patched) - len(shown)} more" if len(method.patched) > len(shown) else ""
    memory = f", {method.kilobytes:.1f} kB" if method.kilobytes >= LEAST_KILOBYTES else ""
    often = f"{method.calls:.1f} calls{memory}, {method.worst:.2f} ms at worst"
    return f"{method.mod}: {method.name} ({method.role}{of}{more}), {often}"


def _micro(ms: float) -> str:
    """Return a short time in microseconds, which is what most methods take."""
    return f"{ms * 1000:7.1f} µs"


def _change(old: float, new: float) -> str:
    return f"{_micro(old)} -> {_micro(new)}"


def _squeezed(name: str) -> str:
    return name.replace(" ", "").lower()
