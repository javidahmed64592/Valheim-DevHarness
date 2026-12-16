using DevHarness.Remote;

using Newtonsoft.Json.Linq;

using UnityEngine;

using Xunit;

namespace DevHarness.Tests;

/// <summary>A command says what's wrong with its arguments, rather than failing somewhere in the game.</summary>
public class ArgumentsTests
{
    private static readonly Arguments Args = new(JObject.Parse(/*lang=json,strict*/
        """{"prefab": "Boar", "level": 2, "distance": 2.5, "tamed": true, "position": [1, 2.5, -3], "nothing": null}"""));

    [Fact]
    public void ValuesAreRead()
    {
        Assert.Equal("Boar", Args.Text("prefab"));
        Assert.Equal(2, Args.Count("level", 1));
        Assert.Equal(2.5f, Args.Number("distance"));
        Assert.Equal(2f, Args.Number("level"));
        Assert.True(Args.Flag("tamed", false));
        Vector3 position = Args.Position("position");
        Assert.Equal((1f, 2.5f, -3f), (position.x, position.y, position.z));
    }

    [Theory]
    [InlineData("missing")]
    [InlineData("nothing")]
    public void WhatIsLeftOutIsTheDefault(string name)
    {
        Assert.Equal("x", Args.Text(name, "x"));
        Assert.Equal(7, Args.Count(name, 7));
        Assert.Equal(1.5f, Args.Number(name, 1.5f));
        Assert.True(Args.Flag(name, true));
    }

    [Fact]
    public void WhatIsMissingOrWrongIsNamed()
    {
        Assert.Equal("id is missing: it must be text.", Assert.Throws<CommandException>(() => Args.Text("id")).Message);
        Assert.Equal("level must be text.", Assert.Throws<CommandException>(() => Args.Text("level", "x")).Message);
        Assert.Equal("distance must be a whole number.", Assert.Throws<CommandException>(() => Args.Count("distance", 1)).Message);
        Assert.Equal("prefab must be true or false.", Assert.Throws<CommandException>(() => Args.Flag("prefab", false)).Message);
        _ = Assert.Throws<CommandException>(() => Args.Position("distance"));
        _ = Assert.Throws<CommandException>(() => Args.Map("prefab"));
    }

    [Theory]
    [InlineData(/*lang=json,strict*/ "[1, 2]")]
    [InlineData(/*lang=json,strict*/ "[1, 2, \"3\"]")]
    [InlineData(/*lang=json,strict*/ "[1, 2, 3, 4]")]
    public void OnlyThreeNumbersAreAPosition(string json)
    {
        Assert.Null(Arguments.ToVector(JToken.Parse(json)));
    }
}
