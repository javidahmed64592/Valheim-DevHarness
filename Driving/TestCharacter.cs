using System.Collections.Generic;
using System.Linq;

using DevHarness.Remote;

using Newtonsoft.Json.Linq;

using UnityEngine;

namespace DevHarness.Driving;

/// <summary>The player's character: what it has and sees, and putting it where a test needs it.</summary>
internal static class TestCharacter
{
    public static Player Player => Player.m_localPlayer switch
    {
        Player player when player != null => player,
        _ => throw new CommandException("There's no character in the world."),
    };

    public static JObject State()
    {
        Player player = Player;
        GameObject hovered = player.GetHoverObject();
        ZNetView hoveredView = hovered != null ? hovered.GetComponentInParent<ZNetView>() : null;
        Character hoveredCreature = player.GetHoverCreature();
        return new JObject
        {
            ["id"] = Things.Id(player.m_nview),
            ["position"] = Arguments.FromVector(player.transform.position),
            ["forward"] = Arguments.FromVector(player.transform.forward),
            ["health"] = player.GetHealth(),
            ["maxHealth"] = player.GetMaxHealth(),
            ["stamina"] = player.GetStamina(),
            ["eitr"] = player.GetEitr(),
            ["dead"] = player.IsDead(),
            ["swinging"] = player.InAttack(),
            // False while a window, the chat or the console has the keyboard.
            ["takesInput"] = player.TakeInput(),
            ["hover"] = hovered == null ? null : new JObject
            {
                ["id"] = Things.Id(hoveredView),
                ["prefab"] = Utils.GetPrefabName(hoveredView != null ? hoveredView.gameObject : hovered),
                ["text"] = Hud.instance.m_hoverName.text,
            },
            ["creature"] = hoveredCreature != null ? Things.Id(hoveredCreature.m_nview) : null,
            // What the tool in hand places, or null without one.
            ["piece"] = player.InPlaceMode() && player.GetSelectedPiece() is { } piece && piece != null ? piece.gameObject.name : null,
            ["effects"] = new JArray(player.GetSEMan().GetStatusEffects().Select(effect => effect.name).ToArray<object>()),
            ["inventory"] = new JArray(player.GetInventory().GetAllItems().Select(Describe).ToArray<object>()),
            ["day"] = EnvMan.instance.GetDay(),
            ["time"] = EnvMan.instance.GetDayFraction(),
            ["weather"] = EnvMan.instance.GetCurrentEnvironment()?.m_name,
            ["lastEvent"] = Events.Last,
        };
    }

    /// <summary>
    /// Turns the camera to a point. Turning moves the camera too, as it isn't in the character's head, so this takes
    /// a few calls in different frames to get there. Returns how many degrees it was off before this one.
    /// </summary>
    public static float LookAt(Vector3 point)
    {
        Transform camera = GameCamera.instance.transform;
        Vector3 direction = (point - camera.position).normalized;
        Player player = Player;
        float off = Vector3.Angle(camera.forward, direction);
        Vector3 flat = new(direction.x, 0f, direction.z);
        if (flat.sqrMagnitude > 0.0001f)
        {
            player.m_lookYaw = Quaternion.LookRotation(flat);
        }

        player.m_lookPitch = Mathf.Clamp(-Mathf.Asin(direction.y) * Mathf.Rad2Deg, -89f, 89f);
        return off;
    }

    /// <summary>The middle of a thing, where to aim to hit it.</summary>
    public static Vector3 Middle(ZNetView view)
    {
        if (view.GetComponent<Character>() is { } character)
        {
            return character.GetCenterPoint();
        }

        Collider collider = view.GetComponentsInChildren<Collider>().FirstOrDefault(found => !found.isTrigger);
        return collider != null ? collider.bounds.center : view.transform.position;
    }

    /// <summary>Puts the character somewhere in the area that's loaded already, standing still.</summary>
    /// <exception cref="CommandException">It's too far away.</exception>
    public static void MoveTo(Vector3 position)
    {
        Player player = Player;
        if (!ZNetScene.instance.IsAreaReady(position))
        {
            throw new CommandException("That's too far away to be loaded. Use the goto console command and wait.");
        }

        player.transform.position = position;
        player.m_body.position = position;
        player.m_body.linearVelocity = Vector3.zero;
        player.m_maxAirAltitude = position.y;
    }

    /// <summary>Puts an item in the inventory, and in the character's hands or on its body if it should be equipped.</summary>
    /// <exception cref="CommandException">There's no such item, no room for it, or it can't be equipped.</exception>
    public static JObject Give(string prefab, int count, int quality, bool equip)
    {
        Player player = Player;
        GameObject item = ObjectDB.instance.GetItemPrefab(prefab);
        if (item == null)
        {
            throw new CommandException($"The game has no item {prefab}.");
        }

        HashSet<ItemDrop.ItemData> before = [.. player.GetInventory().GetAllItems()];
        ItemDrop.ItemData added = player.GetInventory().AddItem(item.name, count, quality, 0, player.GetPlayerID(), player.GetPlayerName(), false)
            ?? throw new CommandException($"There's no room for {count} {prefab}.");
        ItemDrop.ItemData given = player.GetInventory().GetAllItems().Find(found => !before.Contains(found)) ?? added;
        return equip && !player.EquipItem(given) ? throw new CommandException($"{prefab} can't be equipped now.") : Describe(given);
    }

    /// <summary>Picks what the tool in hand places, as clicking on it in the build menu does.</summary>
    /// <exception cref="CommandException">There's no tool in hand, or it can't place that now.</exception>
    public static void SelectPiece(string prefab)
    {
        Player player = Player;
        if (!player.InPlaceMode())
        {
            throw new CommandException("There's no tool for building in hand.");
        }

        Piece piece = player.m_buildPieces.m_pieces.Select(found => found.GetComponent<Piece>())
            .FirstOrDefault(found => found.gameObject.name == prefab)
            ?? throw new CommandException($"The tool in hand has no piece {prefab}.");
        if (!player.SetSelectedPiece(piece))
        {
            throw new CommandException($"The character doesn't know how to build {prefab} yet. The console command nocost on allows every piece.");
        }
    }

    private static JObject Describe(ItemDrop.ItemData item)
    {
        return new JObject
        {
            ["prefab"] = item.m_dropPrefab != null ? item.m_dropPrefab.name : null,
            ["name"] = Localization.instance.Localize(item.m_shared.m_name),
            ["count"] = item.m_stack,
            ["quality"] = item.m_quality,
            ["equipped"] = item.m_equipped,
            ["slot"] = new JArray(item.m_gridPos.x, item.m_gridPos.y),
        };
    }
}
