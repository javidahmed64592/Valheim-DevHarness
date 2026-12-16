using System;
using System.Diagnostics;
using System.Threading;

using DevHarness.Measuring;

using Xunit;

namespace DevHarness.Tests;

/// <summary>The time in a method is its own, whatever it calls and however it ends.</summary>
public sealed class MethodTimerTests : IDisposable
{
    private const int Outer = 0;
    private const int Inner = 1;

    public MethodTimerTests()
    {
        MethodTimer.Start(2);
    }

    public void Dispose()
    {
        _ = MethodTimer.Stop();
    }

    [Fact]
    public void WhatACalledMethodTakesIsItsOwn()
    {
        MethodTimer.Enter(Outer);
        Work(5);
        MethodTimer.Enter(Inner);
        Work(20);
        MethodTimer.Exit(Inner);
        Work(5);
        MethodTimer.Exit(Outer);
        MethodTimer.EndFrame();

        MethodTimer.Totals[] totals = MethodTimer.Stop();
        Assert.Equal((1, 1), (totals[Outer].Calls, totals[Inner].Calls));
        Assert.InRange(Milliseconds(totals[Outer].Ticks), 9.9, 19);
        Assert.InRange(Milliseconds(totals[Inner].Ticks), 19.9, 40);
    }

    [Fact]
    public void AMethodThatEndedWithAnExceptionIsForgotten()
    {
        MethodTimer.Enter(Outer);
        MethodTimer.Enter(Inner);
        MethodTimer.Exit(Outer);
        MethodTimer.Exit(Outer);
        MethodTimer.Enter(Inner);
        MethodTimer.EndFrame();
        MethodTimer.Exit(Inner);

        MethodTimer.Totals[] totals = MethodTimer.Stop();
        Assert.Equal((1, 0), (totals[Outer].Calls, totals[Inner].Calls));
    }

    [Fact]
    public void TheWorstFrameIsKept()
    {
        foreach (int milliseconds in new[] { 2, 10, 2 })
        {
            MethodTimer.Enter(Outer);
            Work(milliseconds);
            MethodTimer.Exit(Outer);
            MethodTimer.EndFrame();
        }

        MethodTimer.Totals totals = MethodTimer.Stop()[Outer];
        Assert.InRange(Milliseconds(totals.TicksWorstFrame), 9.9, 13.9);
        Assert.True(totals.Ticks > totals.TicksWorstFrame);
    }

    [Fact]
    public void AFrameThatIsNotOverDoesNotCount()
    {
        MethodTimer.Enter(Outer);
        Work(5);
        MethodTimer.Exit(Outer);

        Assert.Equal(0, MethodTimer.Stop()[Outer].Ticks);
    }

    [Fact]
    public void OtherThreadsDoNotCount()
    {
        Thread other = new(() =>
        {
            MethodTimer.Enter(Outer);
            MethodTimer.Exit(Outer);
        });
        other.Start();
        other.Join();

        Assert.Equal(0, MethodTimer.Stop()[Outer].Calls);
    }

    [Fact]
    public void NothingCountsOnceStopped()
    {
        MethodTimer.Totals[] totals = MethodTimer.Stop();
        MethodTimer.Enter(Outer);
        MethodTimer.Exit(Outer);

        Assert.Equal(0, totals[Outer].Calls);
    }

    private static void Work(double milliseconds)
    {
        Stopwatch watch = Stopwatch.StartNew();
        while (watch.Elapsed.TotalMilliseconds < milliseconds)
        {
            // Busy, as sleeping can take much longer than asked.
        }
    }

    private static double Milliseconds(double ticks)
    {
        return ticks * 1000 / Stopwatch.Frequency;
    }
}
