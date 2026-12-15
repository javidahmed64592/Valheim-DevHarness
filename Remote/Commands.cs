using System;
using System.Linq;

using BepInEx.Bootstrap;

using DevHarness.Session;

using Newtonsoft.Json.Linq;

using UnityEngine;

namespace DevHarness.Remote;

/// <summary>A command that can't be done, with the reason to send back.</summary>
internal sealed class CommandException(string message) : Exception(message);

/// <summary>The commands the runner can send.</summary>
internal sealed class Commands(WorldStarter starter)
{
    public JToken Run(Request request)
    {
        return request.Command switch
        {
            "status" => Status(),
            "quit" => Quit(),
            _ => throw new CommandException($"There's no command {request.Command}."),
        };
    }

    /// <summary>How far the session has got, where the character is, and what's loaded.</summary>
    private JObject Status()
    {
        Player player = Player.m_localPlayer;
        Vector3 position = player != null ? player.transform.position : Vector3.zero;
        return new JObject
        {
            ["phase"] = starter.Phase.ToString().ToLowerInvariant(),
            ["problem"] = starter.Problem,
            ["world"] = starter.World,
            ["character"] = starter.Character,
            ["position"] = player != null ? new JArray(position.x, position.y, position.z) : null,
            ["game"] = Version.GetVersionString(),
            ["saves"] = Utils.GetSaveDataPath(FileHelpers.FileSource.Auto),
            ["mods"] = new JObject(Chainloader.PluginInfos.Values
                .OrderBy(plugin => plugin.Metadata.Name, StringComparer.Ordinal)
                .Select(plugin => new JProperty(plugin.Metadata.GUID, $"{plugin.Metadata.Name} {plugin.Metadata.Version}"))),
        };
    }

    /// <summary>Closes the game. The game saves the world, as it does when its window is closed.</summary>
    private static JValue Quit()
    {
        Application.Quit();
        return JValue.CreateNull();
    }
}
