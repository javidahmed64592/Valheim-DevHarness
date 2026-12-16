using System.Collections.Generic;

using DevHarness.Session;

using Xunit;

namespace DevHarness.Tests;

/// <summary>The mod only does something when the runner asks for it, completely.</summary>
public class SessionOptionsTests
{
    private readonly Dictionary<string, string> _variables = new()
    {
        [SessionOptions.PortVariable] = "4321",
        [SessionOptions.TokenVariable] = "secret",
        [SessionOptions.HomeVariable] = "/tmp/session",
        [SessionOptions.WorldVariable] = "Dedicated",
        [SessionOptions.CharacterVariable] = "Harness",
    };

    [Fact]
    public void AnOrdinaryGameIsNotATestSession()
    {
        _ = _variables.Remove(SessionOptions.PortVariable);

        Assert.False(Read(out _, out string problem));
        Assert.Null(problem);
    }

    [Fact]
    public void TheRunnersSettingsAreRead()
    {
        Assert.True(Read(out SessionOptions options, out string problem));
        Assert.Null(problem);
        Assert.Equal(4321, options.Port);
        Assert.Equal("secret", options.Token);
        Assert.Equal("/tmp/session", options.Home);
        Assert.Equal("Dedicated", options.World);
        Assert.Equal("Harness", options.Character);
    }

    [Theory]
    [InlineData(SessionOptions.TokenVariable)]
    [InlineData(SessionOptions.HomeVariable)]
    [InlineData(SessionOptions.WorldVariable)]
    [InlineData(SessionOptions.CharacterVariable)]
    public void AMissingSettingIsAProblem(string variable)
    {
        _ = _variables.Remove(variable);

        Assert.False(Read(out _, out string problem));
        Assert.Contains(variable, problem);
    }

    [Theory]
    [InlineData("0")]
    [InlineData("65536")]
    [InlineData("-1")]
    [InlineData("port")]
    public void APortOutOfRangeIsAProblem(string port)
    {
        _variables[SessionOptions.PortVariable] = port;

        Assert.False(Read(out _, out string problem));
        Assert.NotNull(problem);
    }

    [Fact]
    public void ASessionIsAloneUnlessTheRunnerSaysSo()
    {
        Assert.True(Read(out SessionOptions options, out _));
        Assert.Equal(SessionRole.Alone, options.Role);
        Assert.Equal(0, options.PlayPort);
    }

    [Fact]
    public void ASessionCanPlayWithOthers()
    {
        _variables[SessionOptions.RoleVariable] = "guest";
        _variables[SessionOptions.PlayPortVariable] = "5432";

        Assert.True(Read(out SessionOptions options, out _));
        Assert.Equal(SessionRole.Guest, options.Role);
        Assert.Equal(5432, options.PlayPort);
    }

    [Theory]
    [InlineData("spectator", "5432")]
    [InlineData("7", "5432")]
    [InlineData("host", null)]
    [InlineData("host", "0")]
    public void ARoleNeedsToExistAndHaveAPort(string role, string port)
    {
        _variables[SessionOptions.RoleVariable] = role;
        _variables[SessionOptions.PlayPortVariable] = port;

        Assert.False(Read(out _, out string problem));
        Assert.NotNull(problem);
    }

    private bool Read(out SessionOptions options, out string problem)
    {
        return SessionOptions.TryRead(_variables.GetValueOrDefault, out options, out problem);
    }
}
