using System.Collections.Generic;

using DevHarness.Remote;

using HarmonyLib;

using Newtonsoft.Json.Linq;

namespace DevHarness.Driving;

/// <summary>Runs commands in the game's F5 console, with cheats allowed.</summary>
internal static class GameConsole
{
    /// <summary>
    /// Commands the game keeps to the host though they only change the player's own game or character, so a guest can
    /// use them here. The others change the world, which only works in the host's game.
    /// </summary>
    private static readonly HashSet<string> ForOneself =
    [
        "debugmode", "env", "exploremap", "fly", "getstat", "goto", "nocost", "removekeyplayer", "resetcharacter", "resetenv",
        "resetmap", "resetwind", "setkeyplayer", "stats", "tod", "wind",
    ];

    /// <summary>Whether a line from the runner is being run now.</summary>
    public static bool IsRunning { get; private set; }

    /// <summary>Runs a line and returns what the console printed, at most the 300 lines it keeps.</summary>
    /// <exception cref="CommandException">There's no such command, or it can't be used now.</exception>
    public static JArray Run(string line)
    {
        IsRunning = true;
        try
        {
            return RunAllowed(line);
        }
        finally
        {
            IsRunning = false;
        }
    }

    public static bool IsForOneself(Terminal.ConsoleCommand command)
    {
        return ForOneself.Contains(command.Command.ToLowerInvariant());
    }

    private static JArray RunAllowed(string line)
    {
        Console console = Console.instance;
        string name = line.Split(' ')[0].ToLowerInvariant();
        if (console == null || !Terminal.commands.TryGetValue(name, out Terminal.ConsoleCommand command))
        {
            throw new CommandException($"The console has no command {name}.");
        }

        // As devcommands does, without asking about achievements first. They're off in a test session.
        Terminal.m_cheat = true;
        if (!command.IsValid(console))
        {
            throw new CommandException(command.OnlyServer && ZNet.instance != null && !ZNet.instance.IsServer()
                ? $"The console command {name} changes the world, so use it in the host's game or the server."
                : $"The console command {name} can't be used here.");
        }

        List<string> before = console.m_chatBuffer;
        console.m_chatBuffer = [];
        try
        {
            console.TryRunCommand(line);
            return [.. console.m_chatBuffer];
        }
        finally
        {
            console.m_chatBuffer = [.. before, .. console.m_chatBuffer];
        }
    }
}

/// <summary>The game allows no cheats to guests. The runner's lines have them; what's typed in the game doesn't.</summary>
[HarmonyPatch(typeof(Terminal), nameof(Terminal.IsCheatsEnabled))]
internal static class Terminal_IsCheatsEnabled_Patch
{
    private static void Postfix(ref bool __result)
    {
        __result |= GameConsole.IsRunning;
    }
}

[HarmonyPatch(typeof(Terminal.ConsoleCommand), nameof(Terminal.ConsoleCommand.IsValid))]
internal static class ConsoleCommand_IsValid_Patch
{
    private static void Postfix(Terminal.ConsoleCommand __instance, ref bool __result)
    {
        __result |= GameConsole.IsRunning && GameConsole.IsForOneself(__instance);
    }
}
