# Dev Harness

Lets scripts and AI agents test your mods in the real game: starts Valheim hidden in a throwaway test world, drives it and reports back. Does nothing in normal play.

A Valheim mod made with BepInEx, Harmony and Jotunn.

## Before you change something

- The standards and pitfalls for all the mods are in the [ModKit guide](https://github.com/javidahmed64592/Valheim-ModKit/tree/main/docs/source/guide), usually also next to this repository in `../Valheim-ModKit/docs/source/guide/`. Read `standards.rst` before adding code, and `pitfalls.rst` before touching multiplayer, saving, keys or screens.
- [docs/design.md](docs/design.md) says how this mod works and why. Keep it true when you change the mod.
- Look facts about the game up in its files (`modkit`, `../valheim-decompiled`) instead of guessing.

## Commands

```sh
dotnet build -c Release                             # Needs VALHEIM_DIR and BEPINEX_PROFILE_DIR
dotnet format --verify-no-changes                   # A build doesn't report every style error that CI does
dotnet test tests/Tests.csproj                      # Unit tests; they run without the game
devharness --profile Dev check game-checks/driving.py # The harness testing itself in the real game
```

In `runner/`, the Python part:

```sh
uv sync --all-extras                                # Install dependencies
uv run ruff format . && uv run ruff check .         # Formatting and linting
uv run ty check .                                   # Type checking
uv run pytest                                       # Tests with coverage; they don't start the game
```

The `ci-local` skill runs what CI runs for the mod. It tests the last commit with `--full`, so commit first.

## Rules

- Files that all mods share, such as `Directory.Build.props`, are changed in ModKit's `mod-template/` first. CI warns when a copy here differs.
- Every change that users notice gets a line under `## Unreleased` in `CHANGELOG.md`.
- Never commit anything from the game: no assets, no decompiled code.
- A new command needs its C# side in `Remote/Commands.cs`, a method in `runner/valheim_devharness/game.py`, and a line in the guide (`runner/docs/source/`).
- Nothing may weaken `Session/Isolation.cs`. A session that isn't kept apart has to close the game.
- The `devharness` skill in `claude/skills/` is part of the release. Update it when the commands change.
- The mod and the runner have the same version, and are updated together.
