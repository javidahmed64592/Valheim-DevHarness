using System;

using Newtonsoft.Json;
using Newtonsoft.Json.Linq;

namespace DevHarness.Remote;

/// <summary>
/// One command from the runner: a line of JSON such as
/// <c>{"id": 1, "token": "...", "command": "status", "args": {}}</c>.
/// </summary>
internal sealed class Request
{
    public int Id { get; private set; }

    public string Command { get; private set; }

    public JObject Args { get; private set; }

    /// <summary>Reads a line, checking its token. Nothing about a wrong token is given away.</summary>
    public static bool TryParse(string line, string token, out Request request, out string problem)
    {
        request = null;
        problem = null;
        JObject json;
        try
        {
            json = JObject.Parse(line);
        }
        catch (JsonException)
        {
            problem = "Not a JSON object.";
            return false;
        }

        if (!string.Equals(Text(json["token"]), token, StringComparison.Ordinal))
        {
            problem = "Wrong token.";
            return false;
        }

        string command = Text(json["command"]);
        if (string.IsNullOrEmpty(command))
        {
            problem = "No command.";
            return false;
        }

        request = new Request
        {
            Id = json["id"] is { Type: JTokenType.Integer } id ? (int)id : 0,
            Command = command,
            Args = json["args"] as JObject ?? [],
        };
        return true;
    }

    /// <summary>The line that answers a command that worked.</summary>
    public static string Answer(int id, JToken result)
    {
        return new JObject { ["id"] = id, ["ok"] = true, ["result"] = result }.ToString(Formatting.None);
    }

    /// <summary>The line that answers a command that didn't.</summary>
    public static string Refuse(int id, string error)
    {
        return new JObject { ["id"] = id, ["ok"] = false, ["error"] = error }.ToString(Formatting.None);
    }

    private static string Text(JToken value)
    {
        return value is { Type: JTokenType.String } ? (string)value : null;
    }
}
