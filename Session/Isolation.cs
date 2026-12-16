using System;
using System.IO;

using HarmonyLib;

using UnityEngine;

namespace DevHarness.Session;

/// <summary>
/// Keeps a test session away from the player's own game: saves and settings go to the session's folder, Steam Cloud is
/// off, so cloud characters and worlds can't be seen or written, and no achievements are earned.
/// </summary>
internal static class Isolation
{
    /// <summary>Applies it and checks that it worked. When it didn't, the session must not go on.</summary>
    public static bool Apply(Harmony harmony, SessionOptions options, out string problem)
    {
        problem = null;
        if (!IsInside(Application.persistentDataPath, options.Home))
        {
            problem = $"The game's settings are in {Application.persistentDataPath}, outside the session's folder {options.Home}.";
            return false;
        }

        try
        {
            harmony.PatchAll(typeof(Isolation).Assembly);
            LocalPlay.Apply(harmony, options);
        }
        catch (Exception e)
        {
            problem = $"The session couldn't be kept apart from your own game: {e}";
            return false;
        }

        Utils.SetSaveDataPath(Application.persistentDataPath);
        if (FileHelpers.CloudStorageSupported || FileHelpers.CloudStorageSupportedAndEnabled
            || !IsInside(Utils.GetSaveDataPath(FileHelpers.FileSource.Auto), options.Home))
        {
            problem = "Saves would still go to Steam Cloud or outside the session's folder.";
            return false;
        }

        return true;
    }

    /// <summary>Whether a path is the folder or something in it.</summary>
    public static bool IsInside(string path, string folder)
    {
        if (string.IsNullOrEmpty(path) || string.IsNullOrEmpty(folder))
        {
            return false;
        }

        string full = Path.GetFullPath(path).TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar;
        string root = Path.GetFullPath(folder).TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar;
        return full.StartsWith(root, StringComparison.Ordinal);
    }
}

[HarmonyPatch(typeof(FileHelpers), nameof(FileHelpers.CloudStorageSupported), MethodType.Getter)]
internal static class FileHelpers_CloudStorageSupported_Patch
{
    private static bool Prefix(ref bool __result)
    {
        __result = false;
        return false;
    }
}

[HarmonyPatch(typeof(FileHelpers), nameof(FileHelpers.CloudStorageSupportedAndEnabled), MethodType.Getter)]
internal static class FileHelpers_CloudStorageSupportedAndEnabled_Patch
{
    private static bool Prefix(ref bool __result)
    {
        __result = false;
        return false;
    }
}

[HarmonyPatch(typeof(Achievements), nameof(Achievements.CanGetAchievements))]
internal static class Achievements_CanGetAchievements_Patch
{
    private static bool Prefix(ref bool __result)
    {
        __result = false;
        return false;
    }
}
