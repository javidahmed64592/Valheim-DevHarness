using Newtonsoft.Json.Linq;

using UnityEngine;

namespace DevHarness.Remote;

/// <summary>Reads a command's arguments, saying what's wrong with one that's missing or of the wrong kind.</summary>
internal sealed class Arguments(JObject args)
{
    public bool Has(string name)
    {
        return args[name] is { } value && value.Type != JTokenType.Null;
    }

    public string Text(string name)
    {
        return args[name] is { Type: JTokenType.String } value ? (string)value : throw Wrong(name, "text");
    }

    public string Text(string name, string otherwise)
    {
        return Has(name) ? Text(name) : otherwise;
    }

    public float Number(string name)
    {
        return args[name] is { Type: JTokenType.Integer or JTokenType.Float } value ? (float)value : throw Wrong(name, "a number");
    }

    public float Number(string name, float otherwise)
    {
        return Has(name) ? Number(name) : otherwise;
    }

    public int Count(string name, int otherwise)
    {
        return args[name] switch
        {
            _ when !Has(name) => otherwise,
            { Type: JTokenType.Integer } value => (int)value,
            _ => throw Wrong(name, "a whole number"),
        };
    }

    public bool Flag(string name, bool otherwise)
    {
        return args[name] switch
        {
            _ when !Has(name) => otherwise,
            { Type: JTokenType.Boolean } value => (bool)value,
            _ => throw Wrong(name, "true or false"),
        };
    }

    public JObject Map(string name)
    {
        return args[name] as JObject ?? throw Wrong(name, "an object");
    }

    /// <summary>A position as <c>[x, y, z]</c>.</summary>
    /// <exception cref="CommandException">It's missing or something else.</exception>
    public Vector3 Position(string name)
    {
        return ToVector(args[name]) ?? throw Wrong(name, "a position like [x, y, z]");
    }

    /// <summary>The vector a list of three numbers stands for, or null for anything else.</summary>
    public static Vector3? ToVector(JToken value)
    {
        return value is JArray { Count: 3 } list && IsNumber(list[0]) && IsNumber(list[1]) && IsNumber(list[2])
            ? new Vector3((float)list[0], (float)list[1], (float)list[2])
            : null;
    }

    public static JArray FromVector(Vector3 value)
    {
        return new JArray(value.x, value.y, value.z);
    }

    private static bool IsNumber(JToken value)
    {
        return value.Type is JTokenType.Integer or JTokenType.Float;
    }

    private CommandException Wrong(string name, string kind)
    {
        return new CommandException(Has(name) ? $"{name} must be {kind}." : $"{name} is missing: it must be {kind}.");
    }
}
