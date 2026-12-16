using System;
using System.Linq;

using BepInEx.Bootstrap;

using DevHarness.Driving;
using DevHarness.Measuring;
using DevHarness.Session;

using Newtonsoft.Json.Linq;

using UnityEngine;

namespace DevHarness.Remote;

/// <summary>The commands the runner can send.</summary>
internal sealed class Commands(WorldStarter starter)
{
    public JToken Run(Request request)
    {
        Arguments args = new(request.Args);
        return request.Command switch
        {
            "status" => Status(),
            "quit" => Quit(),
            "join" => Do(starter.Join),
            "console" => GameConsole.Run(args.Text("line")),
            "state" => TestCharacter.State(),
            "events" => Events.Since(args.Count("since", 0)),
            "windows" => Windows.Read(),
            "find" => Things.Find(args.Text("prefab", null), args.Number("radius", 30f), args.Count("limit", 100)),
            "thing" => Things.Describe(Things.Get(args.Text("id"))),
            "spawn" => Things.Spawn(args.Text("prefab"), args.Has("position") ? args.Position("position") : null,
                args.Number("distance", 2f), args.Count("level", 1), args.Flag("tamed", false)),
            "remove" => Do(() => Things.Remove(args.Text("id"))),
            "read" => Things.Read(args.Text("id"), args.Map("fields")),
            "write" => Do(() => Things.Write(args.Text("id"), args.Text("name"), args.Text("kind"), request.Args["value"])),
            "look" => TestCharacter.LookAt(args.Has("id") ? TestCharacter.Middle(Things.Get(args.Text("id"))) : args.Position("position")),
            "move" => Do(() => TestCharacter.MoveTo(args.Flag("ground", true) ? Things.OnGround(args.Position("position")) : args.Position("position"))),
            "give" => TestCharacter.Give(args.Text("item"), args.Count("count", 1), args.Count("quality", 1), args.Flag("equip", false)),
            "select" => Do(() => TestCharacter.SelectPiece(args.Text("piece"))),
            "measure" => Do(() => Measurement.Start(args.Flag("methods", false))),
            "measured" => Measurement.Stop(),
            _ => throw new CommandException($"There's no command {request.Command}."),
        };
    }

    private static JValue Do(Action action)
    {
        action();
        return JValue.CreateNull();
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
            ["role"] = starter.Role.ToString().ToLowerInvariant(),
            ["players"] = new JArray(LocalPlay.Players()),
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
        return Do(Application.Quit);
    }
}
