using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;

using DevHarness.Remote;

using Newtonsoft.Json.Linq;

using UnityEngine;

namespace DevHarness.Measuring;

/// <summary>
/// Notes how long every frame takes, how much memory is used up, and if asked how long each method of each mod takes.
/// The frame rate isn't limited meanwhile, so a frame takes as long as the work in it.
/// </summary>
internal sealed class Measurement
{
    /// <summary>
    /// Nothing counts for this long at first: the game takes a few frames to speed up, and compiles the timed methods.
    /// </summary>
    private const double SettleSeconds = 0.5;

    private static Measurement _current;

    private readonly TimedMethods _methods;
    private readonly int _vSync = QualitySettings.vSyncCount;
    private readonly int _frameRate = Application.targetFrameRate;

    /// <summary>The milliseconds of each frame. It has room for a long time, so noting them uses up no memory.</summary>
    private readonly List<double> _frames = [];
    private readonly long _settled;
    private bool _counting;
    private long _frameBegan;
    private long _memory;
    private long _allocated;
    private int _collections;

    private Measurement(bool methods)
    {
        _frames.Capacity = 100000;
        if (methods)
        {
            _methods = new TimedMethods();
            _methods.Apply();
        }

        QualitySettings.vSyncCount = 0;
        Application.targetFrameRate = -1;
        _settled = Stopwatch.GetTimestamp() + (long)(SettleSeconds * Stopwatch.Frequency);
    }

    /// <summary>Starts measuring, from a moment after this on. One that's still running is given up.</summary>
    public static void Start(bool methods)
    {
        _current?.End();
        _current = new Measurement(methods);
    }

    /// <summary>Stops measuring and returns what was measured.</summary>
    /// <exception cref="CommandException">It wasn't measuring, or hadn't got to the first frame.</exception>
    public static JObject Stop()
    {
        Measurement measured = _current ?? throw new CommandException("Nothing is being measured.");
        _current = null;
        JObject result = measured.Result();
        measured.End();
        return measured._frames.Count > 0 ? result : throw new CommandException("It stopped before a frame was measured.");
    }

    /// <summary>At the same point of every frame, where none of the timed methods is running.</summary>
    public static void NextFrame()
    {
        _current?.Count();
    }

    private void Count()
    {
        long now = Stopwatch.GetTimestamp();
        long memory = GC.GetTotalMemory(false);
        if (_counting)
        {
            _frames.Add(Milliseconds(now - _frameBegan));
            // It goes down when the garbage collector frees some, and what was used up in that frame isn't known.
            _allocated += Math.Max(0, memory - _memory);
            MethodTimer.EndFrame();
        }
        else if (now >= _settled)
        {
            _counting = true;
            _collections = GC.CollectionCount(0);
            if (_methods != null)
            {
                MethodTimer.Start(_methods.All.Count);
            }
        }

        _frameBegan = Stopwatch.GetTimestamp();
        _memory = memory;
    }

    private void End()
    {
        _ = MethodTimer.Stop();
        _methods?.Remove();
        QualitySettings.vSyncCount = _vSync;
        Application.targetFrameRate = _frameRate;
    }

    private JObject Result()
    {
        MethodTimer.Totals[] totals = MethodTimer.Stop();
        return new JObject
        {
            ["frames"] = new JArray(_frames.Select(frame => Math.Round(frame, 4))),
            ["allocated"] = _allocated,
            ["collections"] = GC.CollectionCount(0) - _collections,
            ["methods"] = _methods == null || !_counting ? [] : new JArray(_methods.All
                .Select((method, number) => (Method: method, Took: totals[number]))
                .Where(timed => timed.Took.Calls > 0)
                .Select(timed => Describe(timed.Method, timed.Took))),
            ["untimed"] = _methods == null ? [] : JObject.FromObject(_methods.Failed),
        };
    }

    private static JObject Describe(TimedMethod method, MethodTimer.Totals took)
    {
        return new JObject
        {
            ["mod"] = method.Mod,
            ["name"] = method.Name,
            ["role"] = method.Role,
            ["patched"] = new JArray(method.Patched.OrderBy(name => name, StringComparer.Ordinal)),
            ["calls"] = took.Calls,
            ["ms"] = Milliseconds(took.Ticks),
            ["worst"] = Milliseconds(took.TicksWorstFrame),
            ["allocated"] = took.Bytes,
        };
    }

    private static double Milliseconds(double ticks)
    {
        return ticks * 1000 / Stopwatch.Frequency;
    }
}
