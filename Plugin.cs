using BepInEx;
using BepInEx.Logging;

using DevHarness.Measuring;
using DevHarness.Remote;
using DevHarness.Session;

using HarmonyLib;

using UnityEngine;

namespace DevHarness;

/// <summary>
/// Runs a test session when the runner started the game: keeps it away from the player's own saves, loads the test
/// world and answers the runner's commands. Without the runner's settings in the environment it does nothing at all.
/// </summary>
[BepInPlugin(PluginGUID, PluginName, PluginVersion)]
public class DevHarnessPlugin : BaseUnityPlugin
{
    public const string PluginGUID = "javidahmed64592.devharness";
    public const string PluginName = "Dev Harness";
    public const string PluginVersion = "0.1.0";

    internal static ManualLogSource Log { get; private set; }

    private Harmony _harmony;
    private CommandServer _server;
    private WorldStarter _starter;

    private void Awake()
    {
        Log = Logger;
        if (!SessionOptions.TryRead(System.Environment.GetEnvironmentVariable, out SessionOptions options, out string problem))
        {
            if (problem != null)
            {
                Logger.LogError(problem);
                Application.Quit();
            }

            return;
        }

        _harmony = new Harmony(PluginGUID);
        if (!Isolation.Apply(_harmony, options, out problem))
        {
            Logger.LogError(problem + " Closing the game, so the test can't touch your own saves.");
            Application.Quit();
            return;
        }

        Application.runInBackground = true;
        _starter = new WorldStarter(options);
        _server = new CommandServer(options, new Commands(_starter));
        Logger.LogInfo($"Test session: world {options.World}, character {options.Character}, port {options.Port}.");
    }

    private void Update()
    {
        if (_server == null)
        {
            return;
        }

        // The game turns the sound back up as it starts.
        if (AudioListener.volume > 0f)
        {
            AudioListener.volume = 0f;
        }

        Measurement.NextFrame();
        _starter.Update();
        _server.Update();
    }

    private void OnDestroy()
    {
        _server?.Dispose();
        _harmony?.UnpatchSelf();
    }
}
