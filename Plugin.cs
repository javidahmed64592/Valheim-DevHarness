using BepInEx;

using HarmonyLib;

using Jotunn.Utils;

using DevHarness.Core;

namespace DevHarness;

[BepInPlugin(PluginGUID, PluginName, PluginVersion)]
[BepInDependency(Jotunn.Main.ModGuid)]
[NetworkCompatibility(CompatibilityLevel.NotEnforced, VersionStrictness.None)]
public class DevHarnessPlugin : BaseUnityPlugin
{
    public const string PluginGUID = "javidahmed64592.devharness";
    public const string PluginName = "Dev Harness";
    public const string PluginVersion = "0.1.0";

    private Harmony _harmony;

    private void Awake()
    {
        Translations.Load();

        _harmony = new Harmony(PluginGUID);
        _ = SafePatcher.PatchAll(_harmony, Config, Logger);

        ConfigReload.Watch(this, Logger);
    }

    private void OnDestroy()
    {
        ConfigReload.Stop();
        _harmony?.UnpatchSelf();
    }
}
