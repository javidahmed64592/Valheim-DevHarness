using DevHarness.Session;

using Xunit;

namespace DevHarness.Tests;

/// <summary>A session's saves have to be in its own folder.</summary>
public class IsolationTests
{
    [Theory]
    [InlineData("/data/session", true)]
    [InlineData("/data/session/", true)]
    [InlineData("/data/session/config/unity3d", true)]
    [InlineData("/data/session2/config", false)]
    [InlineData("/data/session/../other", false)]
    [InlineData("/home/player/.config", false)]
    [InlineData("", false)]
    [InlineData(null, false)]
    public void OnlyPathsInTheFolderAreInside(string path, bool inside)
    {
        Assert.Equal(inside, Isolation.IsInside(path, "/data/session"));
    }

    [Fact]
    public void NothingIsInsideNoFolder()
    {
        Assert.False(Isolation.IsInside("/data", ""));
    }
}
