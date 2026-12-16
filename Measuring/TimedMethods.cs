using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Reflection.Emit;

using BepInEx;
using BepInEx.Bootstrap;

using HarmonyLib;

using UnityEngine;

namespace DevHarness.Measuring;

/// <summary>A method of a mod that the game runs, and why it does.</summary>
internal sealed class TimedMethod(MethodBase method, string mod, string role)
{
    public MethodBase Method { get; } = method;

    /// <summary>The name of the mod it's in.</summary>
    public string Mod { get; } = mod;

    /// <summary>Such as <c>prefix</c>.</summary>
    public string Role { get; } = role;

    /// <summary>The game's methods it patches.</summary>
    public HashSet<string> Patched { get; } = [];

    public string Name => NameOf(Method);

    public static string NameOf(MethodBase method)
    {
        return (method.DeclaringType?.FullName ?? "") + "." + method.Name;
    }
}

/// <summary>
/// Finds the methods through which mods run every frame, and puts the timer in them: patches, what transpilers put in
/// the game's methods, the updates of mods' own components, and their coroutines.
/// </summary>
internal sealed class TimedMethods
{
    private const string HarmonyId = DevHarnessPlugin.PluginGUID + ".timer";

    private static readonly string[] Updates = ["Update", "LateUpdate", "FixedUpdate", "OnGUI"];
    private static readonly MethodInfo EnterMethod = typeof(MethodTimer).GetMethod(nameof(MethodTimer.Enter));
    private static readonly MethodInfo ExitMethod = typeof(MethodTimer).GetMethod(nameof(MethodTimer.Exit));

    private static readonly Dictionary<MethodBase, int> Numbers = [];

    private readonly Harmony _harmony = new(HarmonyId);
    private readonly Dictionary<Assembly, string> _mods = [];
    private readonly Dictionary<MethodBase, TimedMethod> _found = [];

    /// <summary>The timed methods by number.</summary>
    public List<TimedMethod> All { get; } = [];

    /// <summary>The methods the timer couldn't be put in, with the reason.</summary>
    public Dictionary<string, string> Failed { get; } = [];

    public void Apply()
    {
        foreach (PluginInfo plugin in Chainloader.PluginInfos.Values)
        {
            if (plugin.Instance != null && plugin.Metadata.GUID != DevHarnessPlugin.PluginGUID)
            {
                _mods[plugin.Instance.GetType().Assembly] = plugin.Metadata.Name;
            }
        }

        List<MethodBase> patched = [.. Harmony.GetAllPatchedMethods()];
        foreach (MethodBase original in patched)
        {
            FindPatches(original);
        }

        foreach (Assembly assembly in _mods.Keys)
        {
            foreach (Type type in AccessTools.GetTypesFromAssembly(assembly))
            {
                FindOwnLoops(type);
            }
        }

        HarmonyMethod transpiler = new(AccessTools.Method(typeof(TimedMethods), nameof(Transpiler)));
        foreach (TimedMethod found in _found.Values)
        {
            Numbers[found.Method] = All.Count;
            try
            {
                _ = _harmony.Patch(found.Method, transpiler: transpiler);
                All.Add(found);
            }
            catch (Exception e)
            {
                Failed[found.Name] = e.Message.Split('\n')[0];
            }
        }

        // A short patch may have been compiled into the method it patches, where the timer isn't. Patching marks it as
        // not to be, so compiling the patched methods again calls it.
        foreach (MethodBase original in patched)
        {
            try
            {
                _ = new PatchProcessor(_harmony, original).Patch();
            }
            catch (Exception e)
            {
                Failed[TimedMethod.NameOf(original)] = e.Message.Split('\n')[0];
            }
        }
    }

    public void Remove()
    {
        _harmony.UnpatchSelf();
        Numbers.Clear();
    }

    private void FindPatches(MethodBase original)
    {
        Patches patches = Harmony.GetPatchInfo(original);
        if (patches == null)
        {
            return;
        }

        foreach ((string role, IEnumerable<Patch> some) in new (string, IEnumerable<Patch>)[]
            { ("prefix", patches.Prefixes), ("postfix", patches.Postfixes), ("finalizer", patches.Finalizers) })
        {
            foreach (Patch patch in some)
            {
                Add(patch.PatchMethod, role, original);
            }
        }

        if (patches.Transpilers.Count == 0)
        {
            return;
        }

        try
        {
            foreach (CodeInstruction instruction in PatchProcessor.GetCurrentInstructions(original))
            {
                if (instruction.operand is MethodBase called)
                {
                    Add(called, "transpiler", original);
                }
            }
        }
        catch (Exception e)
        {
            Failed[TimedMethod.NameOf(original)] = e.Message.Split('\n')[0];
        }
    }

    /// <summary>The methods Unity runs by itself: a component's updates, and what a coroutine does between two yields.</summary>
    private void FindOwnLoops(Type type)
    {
        if (typeof(MonoBehaviour).IsAssignableFrom(type))
        {
            foreach (MethodInfo method in type.GetMethods(AccessTools.allDeclared))
            {
                if (Updates.Contains(method.Name) && method.GetParameters().Length == 0)
                {
                    Add(method, "update", null);
                }
            }
        }
        else if (typeof(IEnumerator<object>).IsAssignableFrom(type) && type.IsNested)
        {
            Add(AccessTools.DeclaredMethod(type, nameof(IEnumerator.MoveNext)), "coroutine", null);
        }
    }

    private void Add(MethodBase method, string role, MethodBase original)
    {
        if (method?.DeclaringType == null || method.ContainsGenericParameters || method.IsAbstract
            || !_mods.TryGetValue(method.DeclaringType.Assembly, out string mod))
        {
            return;
        }

        if (!_found.TryGetValue(method, out TimedMethod found))
        {
            found = _found[method] = new TimedMethod(method, mod, role);
        }

        if (original != null)
        {
            _ = found.Patched.Add(original.DeclaringType?.Name + "." + original.Name);
        }
    }

    private static IEnumerable<CodeInstruction> Transpiler(IEnumerable<CodeInstruction> instructions, MethodBase original)
    {
        return AddTimer(instructions, Numbers[original]);
    }

    /// <summary>Puts a call of the timer first, and one before every return.</summary>
    internal static IEnumerable<CodeInstruction> AddTimer(IEnumerable<CodeInstruction> instructions, int number)
    {
        yield return new CodeInstruction(OpCodes.Ldc_I4, number);
        yield return new CodeInstruction(OpCodes.Call, EnterMethod);
        foreach (CodeInstruction instruction in instructions)
        {
            if (instruction.opcode == OpCodes.Ret)
            {
                yield return new CodeInstruction(OpCodes.Ldc_I4, number).MoveLabelsFrom(instruction).MoveBlocksFrom(instruction);
                yield return new CodeInstruction(OpCodes.Call, ExitMethod);
            }

            yield return instruction;
        }
    }
}
