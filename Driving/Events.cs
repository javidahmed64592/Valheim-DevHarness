using System.Collections.Generic;
using System.Linq;

using HarmonyLib;

using Newtonsoft.Json.Linq;

namespace DevHarness.Driving;

/// <summary>
/// What happened in the game, numbered in order, so a script can look at it afterwards: the messages the player saw
/// and the hits on creatures and players.
/// </summary>
internal static class Events
{
    private const int MostKept = 1000;

    private static readonly Queue<JObject> Kept = new();

    /// <summary>The number of the last event, 0 before the first.</summary>
    public static int Last { get; private set; }

    public static void Add(string kind, JObject details)
    {
        JObject happened = new() { ["number"] = ++Last, ["kind"] = kind };
        happened.Merge(details);
        Kept.Enqueue(happened);
        if (Kept.Count > MostKept)
        {
            _ = Kept.Dequeue();
        }
    }

    /// <summary>The events after a number.</summary>
    public static JArray Since(int number)
    {
        return new JArray(Kept.Where(happened => (int)happened["number"] > number).ToArray<object>());
    }
}

[HarmonyPatch(typeof(MessageHud), nameof(MessageHud.ShowMessage))]
internal static class MessageHud_ShowMessage_Patch
{
    private static void Prefix(MessageHud.MessageType type, string text)
    {
        Events.Add("message", new JObject
        {
            ["where"] = type == MessageHud.MessageType.Center ? "center" : "topleft",
            ["text"] = Localization.instance.Localize(text),
        });
    }
}

/// <summary>A hit that landed, before armour or any other mod changes it.</summary>
[HarmonyPatch(typeof(Character), nameof(Character.Damage))]
internal static class Character_Damage_Patch
{
    [HarmonyPriority(Priority.First)]
    private static void Prefix(Character __instance, HitData hit)
    {
        Character attacker = hit.GetAttacker();
        Events.Add("hit", new JObject
        {
            ["id"] = Things.Id(__instance.m_nview),
            ["prefab"] = Utils.GetPrefabName(__instance.gameObject),
            ["attacker"] = attacker != null ? Things.Id(attacker.m_nview) : null,
            ["attackerPrefab"] = attacker != null ? Utils.GetPrefabName(attacker.gameObject) : null,
            ["damage"] = hit.GetTotalDamage(),
        });
    }
}
