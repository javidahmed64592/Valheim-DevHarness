using System.Collections.Generic;
using System.Linq;

using DevHarness.Remote;

using Newtonsoft.Json.Linq;

namespace DevHarness.Driving;

/// <summary>Runs commands in the game's F5 console, with cheats allowed.</summary>
internal static class GameConsole
{
    /// <summary>Runs a line and returns what the console printed, at most the 300 lines it keeps.</summary>
    /// <exception cref="CommandException">There's no such command, or it can't be used now.</exception>
    public static JArray Run(string line)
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
            throw new CommandException($"The console command {name} can't be used here.");
        }

        List<string> before = console.m_chatBuffer;
        console.m_chatBuffer = [];
        try
        {
            console.TryRunCommand(line);
            return new JArray(console.m_chatBuffer.ToArray<object>());
        }
        finally
        {
            console.m_chatBuffer = [.. before, .. console.m_chatBuffer];
        }
    }
}
