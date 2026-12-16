using System;
using System.Globalization;

namespace DevHarness.Session;

/// <summary>How a session plays with the others on this computer.</summary>
internal enum SessionRole
{
    /// <summary>In its own world, which nobody can join.</summary>
    Alone = 0,

    /// <summary>In its own world, which the others join.</summary>
    Host = 1,

    /// <summary>In the host's or server's world.</summary>
    Guest = 2,

    /// <summary>The dedicated server, without a character.</summary>
    Server = 3,
}

/// <summary>What the runner asks for, passed in environment variables so it can't be left on by accident.</summary>
internal sealed class SessionOptions
{
    public const string PortVariable = "DEVHARNESS_PORT";
    public const string TokenVariable = "DEVHARNESS_TOKEN";
    public const string HomeVariable = "DEVHARNESS_HOME";
    public const string WorldVariable = "DEVHARNESS_WORLD";
    public const string CharacterVariable = "DEVHARNESS_CHARACTER";
    public const string RoleVariable = "DEVHARNESS_ROLE";
    public const string PlayPortVariable = "DEVHARNESS_PLAY_PORT";

    /// <summary>The port on this computer the plugin listens on.</summary>
    public int Port { get; private set; }

    /// <summary>A secret made for this session, sent with every command.</summary>
    public string Token { get; private set; }

    /// <summary>The folder the session's saves and settings must stay in.</summary>
    public string Home { get; private set; }

    public string World { get; private set; }

    public string Character { get; private set; }

    public SessionRole Role { get; private set; }

    /// <summary>The port on this computer the sessions play together through. 0 when the session is alone.</summary>
    public int PlayPort { get; private set; }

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

        if (!TryReadPort(port, out int number))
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

        SessionRole role = SessionRole.Alone;
        int playPort = 0;
        string roleText = variable(RoleVariable);
        if (!string.IsNullOrEmpty(roleText) && (!Enum.TryParse(roleText, ignoreCase: true, out role) || !Enum.IsDefined(typeof(SessionRole), role)))
        {
            problem = $"{RoleVariable} isn't a role: {roleText}.";
            return false;
        }

        if (role != SessionRole.Alone && !TryReadPort(variable(PlayPortVariable), out playPort))
        {
            problem = $"{PlayPortVariable} isn't a port: {variable(PlayPortVariable)}.";
            return false;
        }

        options = new SessionOptions
        {
            Port = number,
            Token = variable(TokenVariable),
            Home = variable(HomeVariable),
            World = variable(WorldVariable),
            Character = variable(CharacterVariable),
            Role = role,
            PlayPort = playPort,
        };
        return true;
    }

    private static bool TryReadPort(string text, out int port)
    {
        return int.TryParse(text, NumberStyles.None, CultureInfo.InvariantCulture, out port) && port is >= 1 and <= 65535;
    }
}
