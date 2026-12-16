using System;
using System.Globalization;

namespace DevHarness.Session;

/// <summary>What the runner asks for, passed in environment variables so it can't be left on by accident.</summary>
internal sealed class SessionOptions
{
    public const string PortVariable = "DEVHARNESS_PORT";
    public const string TokenVariable = "DEVHARNESS_TOKEN";
    public const string HomeVariable = "DEVHARNESS_HOME";
    public const string WorldVariable = "DEVHARNESS_WORLD";
    public const string CharacterVariable = "DEVHARNESS_CHARACTER";

    /// <summary>The port on this computer the plugin listens on.</summary>
    public int Port { get; private set; }

    /// <summary>A secret made for this session, sent with every command.</summary>
    public string Token { get; private set; }

    /// <summary>The folder the session's saves and settings must stay in.</summary>
    public string Home { get; private set; }

    public string World { get; private set; }

    public string Character { get; private set; }

    /// <summary>
    /// Reads the options. Without a port this isn't a test session, which is no problem; with one, anything missing is.
    /// </summary>
    public static bool TryRead(Func<string, string> variable, out SessionOptions options, out string problem)
    {
        options = null;
        problem = null;
        string port = variable(PortVariable);
        if (string.IsNullOrEmpty(port))
        {
            return false;
        }

        if (!int.TryParse(port, NumberStyles.None, CultureInfo.InvariantCulture, out int number) || number is < 1 or > 65535)
        {
            problem = $"{PortVariable} isn't a port: {port}.";
            return false;
        }

        foreach (string name in new[] { TokenVariable, HomeVariable, WorldVariable, CharacterVariable })
        {
            if (string.IsNullOrEmpty(variable(name)))
            {
                problem = $"{PortVariable} is set but {name} isn't.";
                return false;
            }
        }

        options = new SessionOptions
        {
            Port = number,
            Token = variable(TokenVariable),
            Home = variable(HomeVariable),
            World = variable(WorldVariable),
            Character = variable(CharacterVariable),
        };
        return true;
    }
}
