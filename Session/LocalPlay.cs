using System;
using System.Linq;
using System.Net;
using System.Net.Sockets;

using HarmonyLib;

using Splatform;

namespace DevHarness.Session;

/// <summary>
/// Lets test sessions on this computer play together. Through Steam they can't, as they all use the same account, so
/// they're connected directly instead, on this computer only, and Steam isn't told there's a game to join. Each player gets an identity made from the character's name, as the game tells players apart by it.
/// </summary>
internal static class LocalPlay
{
    /// <summary>What the identities start with. The game takes it for a platform other than Steam.</summary>
    private const string Platform = "DevHarness";

    private static SessionOptions _options;

    /// <summary>Whether this session plays with others.</summary>
    public static bool IsOn => _options != null && _options.Role != SessionRole.Alone;

    /// <summary>Whether the others join this session.</summary>
    public static bool IsHost => IsOn && _options.Role != SessionRole.Guest;

    /// <summary>Whether others can join now.</summary>
    public static bool IsOpen => IsHost && ZNet.instance != null && ZNet.instance.m_hostSocket != null;

    /// <summary>The player of this session.</summary>
    public static PlatformUserID Me => IdentityOf(_options.Character);

    public static void Apply(Harmony harmony, SessionOptions options)
    {
        _options = options;
        if (!IsOn)
        {
            return;
        }

        // Only the game has this one, not the dedicated server, which has no player of its own.
        Type user = Type.GetType("Splatform.Steam.SteamLocalUser, Splatform.Steam");
        if (user != null)
        {
            _ = harmony.Patch(AccessTools.PropertyGetter(user, nameof(IUser.PlatformUserID)),
                prefix: new HarmonyMethod(typeof(LocalPlay), nameof(UseMyIdentity)));
            _ = harmony.Patch(AccessTools.PropertyGetter(user, nameof(IUser.DisplayName)),
                prefix: new HarmonyMethod(typeof(LocalPlay), nameof(UseMyName)));
        }
        else if (options.Role != SessionRole.Server)
        {
            throw new MissingMemberException("The game's Steam user wasn't found, so the players couldn't be told apart.");
        }
    }

    public static PlatformUserID IdentityOf(string character)
    {
        return new PlatformUserID(Platform, character);
    }

    /// <summary>Waits for other sessions to connect, in place of Steam.</summary>
    /// <exception cref="SocketException">The port is taken.</exception>
    public static void Open(ZNet net)
    {
        net.m_hostSocket = LocalSocket.Listen(_options.PlayPort, NameOf);
        DevHarnessPlugin.Log.LogInfo($"Other sessions can join on port {_options.PlayPort}.");
    }

    /// <summary>Joins the host, in place of Steam. Without one, the game goes back to the main menu by itself.</summary>
    public static void Join(ZNet net)
    {
        LocalSocket socket;
        try
        {
            socket = LocalSocket.Connect(_options.PlayPort);
        }
        catch (SocketException e)
        {
            DevHarnessPlugin.Log.LogError($"There's no host on port {_options.PlayPort}: {e.Message}");
            ZNet.m_connectionStatus = ZNet.ConnectionStatus.ErrorConnectFailed;
            return;
        }

        net.OnNewConnection(new ZNetPeer(socket, server: true));
        ZNet.m_connectionStatus = ZNet.ConnectionStatus.Connecting;
        ZNet.m_externalError = ZNet.ConnectionStatus.None;
        net.m_connectingDialog.gameObject.SetActive(true);
    }

    /// <summary>The players that are connected, with this session's own.</summary>
    public static string[] Players()
    {
        return ZNet.instance == null ? [] : [.. ZNet.instance.GetPlayerList().Select(player => player.m_name)];
    }

    /// <summary>Who a connection is with, as the game has it in its lists of admins and banned players.</summary>
    private static string NameOf(LocalSocket socket)
    {
        string name = ZNet.instance != null ? ZNet.instance.m_peers.Find(peer => peer.m_socket == socket)?.m_playerName : null;
        return string.IsNullOrEmpty(name) ? IPAddress.Loopback.ToString() : IdentityOf(name).ToString();
    }

    private static bool UseMyIdentity(ref PlatformUserID __result)
    {
        __result = Me;
        return false;
    }

    private static bool UseMyName(ref string __result)
    {
        __result = _options.Character;
        return false;
    }
}

[HarmonyPatch(typeof(ZNet), nameof(ZNet.Awake))]
internal static class ZNet_Awake_Patch
{
    private static void Prefix()
    {
        if (LocalPlay.IsOn)
        {
            ZNet.m_onlineBackend = OnlineBackendType.CustomSocket;
        }
    }
}

[HarmonyPatch(typeof(ZNet), nameof(ZNet.OpenServer))]
internal static class ZNet_OpenServer_Patch
{
    private static bool Prefix(ZNet __instance)
    {
        if (!LocalPlay.IsOn)
        {
            return true;
        }

        LocalPlay.Open(__instance);
        return false;
    }
}

[HarmonyPatch(typeof(ZNet), nameof(ZNet.ClientConnect))]
internal static class ZNet_ClientConnect_Patch
{
    private static bool Prefix(ZNet __instance)
    {
        if (!LocalPlay.IsOn)
        {
            return true;
        }

        LocalPlay.Join(__instance);
        return false;
    }
}

/// <summary>The game leaves the identity empty for players who aren't connected through Steam or PlayFab.</summary>
[HarmonyPatch(typeof(ZNet), nameof(ZNet.UpdatePlayerHistory))]
internal static class ZNet_UpdatePlayerHistory_Patch
{
    private static void Prefix(ZNet __instance)
    {
        if (!LocalPlay.IsHost)
        {
            return;
        }

        for (int i = 0; i < __instance.m_players.Count; i++)
        {
            ZNet.PlayerInfo player = __instance.m_players[i];
            player.m_userInfo.m_id = LocalPlay.IdentityOf(player.m_name);
            player.m_userInfo.m_displayName = player.m_name;
            player.m_userInfo.m_serverAssignedDisplayName = player.m_name;
            __instance.m_players[i] = player;
        }
    }
}

/// <summary>As a world the harness starts itself: a new one always gets the same seed.</summary>
[HarmonyPatch(typeof(World), nameof(World.GetCreateWorld))]
internal static class World_GetCreateWorld_Patch
{
    private static bool Prefix(string name, ref World __result)
    {
        __result = WorldStarter.LoadOrCreate(name);
        return false;
    }
}
