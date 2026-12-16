using System.Collections.Generic;
using System.Linq;
using System.Reflection.Emit;

using DevHarness.Measuring;

using HarmonyLib;

using Xunit;

namespace DevHarness.Tests;

/// <summary>The timer is called first, and before every way out of a method.</summary>
public class TimedMethodsTests
{
    [Fact]
    public void EveryReturnStopsTheTimer()
    {
        Label end = default;
        CodeInstruction last = new(OpCodes.Ret);
        last.labels.Add(end);
        CodeInstruction[] body = [new(OpCodes.Ldarg_0), new(OpCodes.Brtrue, end), new(OpCodes.Ret), last];

        List<CodeInstruction> timed = [.. TimedMethods.AddTimer(body, 7)];

        Assert.Equal(
            [
                OpCodes.Ldc_I4, OpCodes.Call, OpCodes.Ldarg_0, OpCodes.Brtrue,
                OpCodes.Ldc_I4, OpCodes.Call, OpCodes.Ret,
                OpCodes.Ldc_I4, OpCodes.Call, OpCodes.Ret,
            ],
            timed.Select(instruction => instruction.opcode));
        Assert.All(timed.Where(instruction => instruction.opcode == OpCodes.Ldc_I4), number => Assert.Equal(7, number.operand));
        Assert.Equal(nameof(MethodTimer.Enter), ((System.Reflection.MethodInfo)timed[1].operand).Name);
        Assert.Equal(nameof(MethodTimer.Exit), ((System.Reflection.MethodInfo)timed[5].operand).Name);
    }

    /// <summary>A jump to the return would otherwise skip the timer.</summary>
    [Fact]
    public void AJumpToTheReturnGoesToTheTimer()
    {
        Label end = default;
        CodeInstruction last = new(OpCodes.Ret);
        last.labels.Add(end);

        List<CodeInstruction> timed = [.. TimedMethods.AddTimer([last], 0)];

        Assert.Equal([end], timed[2].labels);
        Assert.Empty(timed[4].labels);
    }
}
