using DevHarness.Remote;

using Newtonsoft.Json.Linq;

using Xunit;

namespace DevHarness.Tests;

/// <summary>Commands come as lines of JSON, and only with the session's token.</summary>
public class RequestTests
{
    [Fact]
    public void ACommandIsRead()
    {
        Assert.True(Request.TryParse(/*lang=json,strict*/ """{"id": 7, "token": "secret", "command": "status", "args": {"a": 1}}""",
            "secret", out Request request, out _));
        Assert.Equal(7, request.Id);
        Assert.Equal("status", request.Command);
        Assert.Equal(1, (int)request.Args["a"]);
    }

    [Fact]
    public void ArgumentsCanBeLeftOut()
    {
        Assert.True(Request.TryParse(/*lang=json,strict*/ """{"id": 1, "token": "secret", "command": "quit"}""", "secret",
            out Request request, out _));
        Assert.Empty(request.Args);
    }

    [Theory]
    [InlineData(/*lang=json,strict*/ """{"id": 1, "token": "guess", "command": "quit"}""")]
    [InlineData(/*lang=json,strict*/ """{"id": 1, "command": "quit"}""")]
    [InlineData(/*lang=json,strict*/ """{"id": 1, "token": 5, "command": "quit"}""")]
    [InlineData(/*lang=json,strict*/ """{"id": 1, "token": "secret"}""")]
    [InlineData("""["secret"]""")]
    [InlineData("GET / HTTP/1.1")]
    [InlineData("")]
    public void AnythingElseIsRefused(string line)
    {
        Assert.False(Request.TryParse(line, "secret", out _, out string problem));
        Assert.NotNull(problem);
    }

    [Fact]
    public void AnswersAreOneLine()
    {
        string answer = Request.Answer(3, new JObject { ["text"] = "two\nlines" });

        Assert.DoesNotContain("\n", answer);
        Assert.Equal("two\nlines", (string)JObject.Parse(answer)["result"]["text"]);
        Assert.False((bool)JObject.Parse(Request.Refuse(3, "no"))["ok"]);
    }
}
