using System;
using System.Collections.Generic;
using System.Linq;

using DevHarness.Remote;

using Newtonsoft.Json.Linq;

using UnityEngine;

namespace DevHarness.Driving;

/// <summary>Finds, makes and removes the things in the world around the player, and reads what's saved on them.</summary>
internal static class Things
{
    public static string Id(ZNetView view)
    {
        return view != null && view.IsValid() ? view.GetZDO().m_uid.ToString() : null;
    }

    /// <summary>The loaded thing with an id from <see cref="Describe"/>.</summary>
    /// <exception cref="CommandException">It isn't there.</exception>
    public static ZNetView Get(string id)
    {
        return ZNetScene.instance.m_instances.Values.FirstOrDefault(view => view != null && Id(view) == id)
            ?? throw new CommandException($"There's nothing with the id {id} nearby. It may have died, been picked up or been too far away.");
    }

    /// <summary>The loaded things within a radius of the player, nearest first.</summary>
    public static JArray Find(string prefab, float radius, int limit)
    {
        Vector3 center = TestCharacter.Player.transform.position;
        return new JArray(ZNetScene.instance.m_instances.Values
            .Where(view => view != null && view.IsValid() && view.gameObject != TestCharacter.Player.gameObject
                && (prefab == null || string.Equals(Utils.GetPrefabName(view.gameObject), prefab, StringComparison.OrdinalIgnoreCase)))
            .Select(view => (View: view, Distance: Vector3.Distance(center, view.transform.position)))
            .Where(found => found.Distance <= radius)
            .OrderBy(found => found.Distance)
            .Take(limit)
            .Select(found => Describe(found.View))
            .ToArray<object>());
    }

    public static JObject Describe(ZNetView view)
    {
        JObject thing = new()
        {
            ["id"] = Id(view),
            ["prefab"] = Utils.GetPrefabName(view.gameObject),
            ["position"] = Arguments.FromVector(view.transform.position),
            ["distance"] = Vector3.Distance(TestCharacter.Player.transform.position, view.transform.position),
        };
        if (view.GetComponentInChildren<Hoverable>() is { } hoverable)
        {
            thing["name"] = Localization.instance.Localize(hoverable.GetHoverName());
            thing["hover"] = Localization.instance.Localize(hoverable.GetHoverText());
        }

        if (view.GetComponent<Character>() is { } character)
        {
            thing["health"] = character.GetHealth();
            thing["maxHealth"] = character.GetMaxHealth();
            thing["level"] = character.GetLevel();
            thing["tamed"] = character.IsTamed();
        }
        else if (view.GetComponent<WearNTear>() is { } piece)
        {
            thing["health"] = piece.GetHealthPercentage() * piece.m_health;
            thing["maxHealth"] = piece.m_health;
        }

        if (view.GetComponent<ItemDrop>() is { } item)
        {
            thing["count"] = item.m_itemData.m_stack;
        }

        return thing;
    }

    /// <summary>Makes a thing, on the ground in front of the player unless a position is given.</summary>
    /// <exception cref="CommandException">There's no such prefab.</exception>
    public static JObject Spawn(string prefab, Vector3? position, float distance, int level, bool tamed)
    {
        GameObject template = ZNetScene.instance.GetPrefab(prefab);
        if (template == null)
        {
            throw new CommandException($"The game has no prefab {prefab}.");
        }

        if (template.GetComponent<ZNetView>() == null)
        {
            throw new CommandException($"{prefab} isn't a thing in the world, so it couldn't be found again.");
        }

        Transform player = TestCharacter.Player.transform;
        Vector3 place = position ?? OnGround(player.position + (player.forward * distance));
        ZNetView view = UnityEngine.Object.Instantiate(template, place, Quaternion.LookRotation(-player.forward)).GetComponent<ZNetView>();
        if (view.GetComponent<Character>() is { } character)
        {
            if (level > 1)
            {
                character.SetLevel(level);
            }

            if (tamed)
            {
                character.SetTamed(true);
            }
        }

        return Describe(view);
    }

    public static void Remove(string id)
    {
        ZNetView view = Get(id);
        if (view.GetComponent<Player>() != null)
        {
            throw new CommandException("A player can't be removed.");
        }

        view.ClaimOwnership();
        ZNetScene.instance.Destroy(view.gameObject);
    }

    /// <summary>Reads saved values, such as <c>{"level": "int"}</c>. One that isn't set is null, or 0 for a long.</summary>
    public static JObject Read(string id, JObject fields)
    {
        ZDO zdo = Get(id).GetZDO();
        JObject values = [];
        foreach (KeyValuePair<string, JToken> field in fields)
        {
            values[field.Key] = ReadField(zdo, field.Key, field.Value.ToString());
        }

        return values;
    }

    /// <summary>Saves a value on a thing, as its owner.</summary>
    /// <exception cref="CommandException">The value isn't of that kind.</exception>
    public static void Write(string id, string name, string kind, JToken value)
    {
        ZNetView view = Get(id);
        view.ClaimOwnership();
        ZDO zdo = view.GetZDO();
        try
        {
            switch (kind)
            {
                case "int":
                    zdo.Set(name, (int)value);
                    break;
                case "bool":
                    zdo.Set(name, (bool)value);
                    break;
                case "float":
                    zdo.Set(name, (float)value);
                    break;
                case "long":
                    zdo.Set(name, (long)value);
                    break;
                case "string":
                    zdo.Set(name, (string)value);
                    break;
                case "vector" when Arguments.ToVector(value) is { } vector:
                    zdo.Set(name, vector);
                    break;
                default:
                    throw UnknownKind(kind);
            }
        }
        catch (Exception e) when (e is ArgumentException or FormatException or InvalidCastException or NullReferenceException)
        {
            throw new CommandException($"{value} isn't a {kind}.");
        }
    }

    /// <summary>The spot on the ground or floor at or below a position, looking from a little above it.</summary>
    public static Vector3 OnGround(Vector3 position)
    {
        return ZoneSystem.instance.FindFloor(position + (Vector3.up * 2f), out float height) || ZoneSystem.instance.GetSolidHeight(position, out height)
            ? new Vector3(position.x, height, position.z)
            : position;
    }

    private static JToken ReadField(ZDO zdo, string name, string kind)
    {
        return kind switch
        {
            "int" => zdo.GetInt(name, out int value) ? value : null,
            "bool" => zdo.GetBool(name, out bool value) ? value : null,
            "float" => zdo.GetFloat(name, out float value) ? value : null,
            // The game has no way to tell a missing one from 0.
            "long" => zdo.GetLong(name),
            "string" => zdo.GetString(name, out string value) ? value : null,
            "vector" => zdo.GetVec3(name, out Vector3 value) ? Arguments.FromVector(value) : null,
            _ => throw UnknownKind(kind),
        };
    }

    private static CommandException UnknownKind(string kind)
    {
        return new CommandException($"{kind} isn't a kind of saved value: use int, bool, float, long, string or vector.");
    }
}
