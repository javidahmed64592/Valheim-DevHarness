using System;
using System.Diagnostics;

namespace DevHarness.Measuring;

/// <summary>
/// Adds up the time spent and memory used up in each timed method. What a timed method called by another takes counts
/// for the one that was called only, so the sum of them all is what the mods take. Nothing here uses up memory.
/// </summary>
internal static class MethodTimer
{
    private const int Deepest = 256;

    private static readonly int[] Running = new int[Deepest];
    private static readonly long[] Began = new long[Deepest];
    private static readonly long[] InCalled = new long[Deepest];
    private static readonly int[] CallsMade = new int[Deepest];
    private static readonly long[] Memory = new long[Deepest];
    private static readonly long[] BytesInCalled = new long[Deepest];

    private static int _depth;
    private static int _thread;
    private static bool _on;
    private static Totals[] _totals = [];

    /// <summary>What timing itself adds to each call: the part that's counted as the method's, and as its caller's.</summary>
    private static double _costInside;
    private static double _costOutside;

    /// <summary>What one method took, in stopwatch ticks.</summary>
    internal struct Totals
    {
        public int Calls;

        /// <summary>The time in the method itself, with what timing it cost taken off.</summary>
        public double Ticks;

        public double TicksThisFrame;
        public double TicksWorstFrame;

        /// <summary>
        /// The bytes of memory used up. The game only counts whole blocks of it, so a small use shows as nothing most
        /// times and as a block now and then: right on average, over many calls.
        /// </summary>
        public long Bytes;
    }

    /// <summary>Starts adding up, from zero, for methods numbered from 0. Only this thread's calls count.</summary>
    public static void Start(int methods)
    {
        _thread = Environment.CurrentManagedThreadId;
        Calibrate();
        Reset(methods);
        _on = true;
    }

    /// <summary>Stops and returns the totals of the whole frames by the methods' numbers.</summary>
    public static Totals[] Stop()
    {
        _on = false;
        return _totals;
    }

    /// <summary>Between two frames, when no timed method runs.</summary>
    public static void EndFrame()
    {
        // A method that ended with an exception is still on the stack.
        _depth = 0;
        for (int method = 0; method < _totals.Length; method++)
        {
            ref Totals totals = ref _totals[method];
            totals.Ticks += totals.TicksThisFrame;
            totals.TicksWorstFrame = Math.Max(totals.TicksWorstFrame, totals.TicksThisFrame);
            totals.TicksThisFrame = 0;
        }
    }

    /// <summary>Called first in a timed method.</summary>
    public static void Enter(int method)
    {
        if (!_on || Environment.CurrentManagedThreadId != _thread || _depth == Deepest)
        {
            return;
        }

        int depth = _depth++;
        Running[depth] = method;
        InCalled[depth] = 0;
        CallsMade[depth] = 0;
        BytesInCalled[depth] = 0;
        Memory[depth] = GC.GetTotalMemory(false);
        Began[depth] = Stopwatch.GetTimestamp();
    }

    /// <summary>Called last in a timed method.</summary>
    public static void Exit(int method)
    {
        if (!_on || Environment.CurrentManagedThreadId != _thread)
        {
            return;
        }

        long now = Stopwatch.GetTimestamp();
        int depth = _depth - 1;
        while (depth >= 0 && Running[depth] != method)
        {
            // One that ended with an exception.
            depth--;
        }

        if (depth < 0)
        {
            return;
        }

        _depth = depth;
        long bytes = Math.Max(0, GC.GetTotalMemory(false) - Memory[depth]);
        long took = now - Began[depth];
        ref Totals totals = ref _totals[method];
        totals.Calls++;
        totals.TicksThisFrame += Math.Max(0, took - InCalled[depth] - _costInside - (CallsMade[depth] * _costOutside));
        totals.Bytes += Math.Max(0, bytes - BytesInCalled[depth]);
        if (depth > 0)
        {
            BytesInCalled[depth - 1] += bytes;
            InCalled[depth - 1] += took;
            CallsMade[depth - 1]++;
        }
    }

    private static void Reset(int methods)
    {
        _depth = 0;
        _totals = new Totals[methods];
    }

    /// <summary>Times methods that do nothing, to know what timing costs.</summary>
    private static void Calibrate()
    {
        const int rounds = 5;
        const int calls = 10000;
        double inside = double.MaxValue;
        double outside = double.MaxValue;
        _on = true;
        for (int round = 0; round < rounds; round++)
        {
            _costInside = _costOutside = 0;
            Reset(2);
            Enter(0);
            for (int call = 0; call < calls; call++)
            {
                Enter(1);
                Exit(1);
            }

            Exit(0);
            inside = Math.Min(inside, _totals[1].TicksThisFrame / calls);
            outside = Math.Min(outside, _totals[0].TicksThisFrame / calls);
        }

        _on = false;
        _costInside = inside;
        _costOutside = outside;
    }
}
