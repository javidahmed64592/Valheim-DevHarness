using System;

using UnityEngine;

namespace DevHarness.Session;

/// <summary>How far the session has got.</summary>
internal enum SessionPhase
{
    /// <summary>The game is starting, up to the main menu.</summary>
    Starting = 0,

    /// <summary>The test world is loading.</summary>
    Loading = 1,

    /// <summary>The character stands in the world and the loading screen is gone.</summary>
    Playing = 2,

    /// <summary>The world couldn't be started, see <see cref="WorldStarter.Problem"/>.</summary>
    Failed = 3,
}

/// <summary>
/// Goes from the main menu straight into the test world, as the menu's own buttons do, with a new character if there
/// isn't one yet. The world isn't opened to other players.
/// </summary>
internal sealed class WorldStarter(SessionOptions options)
{
    /// <summary>Frames to leave the main menu after it appears, so the game and other mods finish setting it up.</summary>
    private const int MenuFrames = 10;

    private int _menuFrames;

    public SessionPhase Phase { get; private set; }

    public string Problem { get; private set; }

    public string World => options.World;

    public string Character => options.Character;

    public void Update()
    {
        switch (Phase)
        {
            case SessionPhase.Starting when FejdStartup.instance != null && ++_menuFrames > MenuFrames:
                StartWorld();
                break;
            case SessionPhase.Loading when IsPlaying():
                Phase = SessionPhase.Playing;
                DevHarnessPlugin.Log.LogInfo("In the world.");
                break;
            case SessionPhase.Loading when FejdStartup.instance != null && !FejdStartup.instance.m_startingWorld && ZNet.instance == null
                && ZNet.GetConnectionStatus() > ZNet.ConnectionStatus.Connected:
                Fail($"The game went back to the main menu: {ZNet.GetConnectionStatus()}.");
                break;
        }
    }

    private void StartWorld()
    {
        try
        {
            // Written to disk by the runner, after the game may have listed the saves.
            SaveSystem.InvalidateCache();
            string character = options.Character.ToLowerInvariant();
            if (!PlayerProfile.HaveProfile(character))
            {
                PlayerProfile profile = new(character, FileHelpers.FileSource.Local) { m_firstSpawn = false };
                profile.SetName(options.Character);
                if (!profile.Save())
                {
                    Fail($"The character {options.Character} couldn't be saved.");
                    return;
                }
            }

            Game.SetProfile(character, FileHelpers.FileSource.Local);
            World world = global::World.GetCreateWorld(options.World, FileHelpers.FileSource.Local);
            if (world.m_dataError != global::World.SaveDataError.None)
            {
                Fail($"The world {options.World} couldn't be loaded: {world.m_dataError}.");
                return;
            }

            ZNet.m_onlineBackend = OnlineBackendType.Steamworks;
            ZNet.SetServer(server: true, openServer: false, publicServer: false, world.m_name, "", world);
            ZNet.ResetServerHost();
            FejdStartup menu = FejdStartup.instance;
            menu.m_startingWorld = true;
            menu.m_instantStart = true;
            menu.TransitionToMainScene();
            Phase = SessionPhase.Loading;
            DevHarnessPlugin.Log.LogInfo($"Starting world {world.m_name}.");
        }
        catch (Exception e)
        {
            Fail($"The world couldn't be started: {e}");
        }
    }

    private void Fail(string problem)
    {
        Phase = SessionPhase.Failed;
        Problem = problem;
        DevHarnessPlugin.Log.LogError(problem);
    }

    private static bool IsPlaying()
    {
        Player player = Player.m_localPlayer;
        return player != null && !player.InIntro() && !player.IsTeleporting() && Hud.instance != null
            && (!Hud.instance.m_loadingScreen.gameObject.activeSelf || Mathf.Approximately(Hud.instance.m_loadingScreen.alpha, 0f))
            && ZNetScene.instance != null && ZNetScene.instance.IsAreaReady(player.transform.position);
    }
}
