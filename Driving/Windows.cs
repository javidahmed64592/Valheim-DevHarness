using System.Collections.Generic;
using System.Linq;

using Newtonsoft.Json.Linq;

using TMPro;

using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace DevHarness.Driving;

/// <summary>Reads what's on the screen: the texts, and the buttons and fields that can be clicked.</summary>
internal static class Windows
{
    private static readonly Vector3[] Corners = new Vector3[4];

    public static JObject Read()
    {
        return new JObject
        {
            ["size"] = new JArray(Screen.width, Screen.height),
            ["texts"] = new JArray(Object.FindObjectsByType<TMP_Text>(FindObjectsSortMode.None)
                .Where(IsSeen)
                .Select(text => new JObject { ["text"] = text.text, ["at"] = Middle(text.rectTransform, text.canvas), ["box"] = Box(text) })
                .Where(IsOnScreen)
                .ToArray<object>()),
            ["controls"] = new JArray(Object.FindObjectsByType<Selectable>(FindObjectsSortMode.None)
                .Where(control => control.isActiveAndEnabled)
                .Select(Describe)
                .Where(control => control != null && IsOnScreen(control))
                .ToArray<object>()),
        };
    }

    private static JObject Describe(Selectable control)
    {
        Canvas canvas = control.GetComponentInParent<Canvas>();
        if (canvas == null || !canvas.isActiveAndEnabled || control.transform is not RectTransform rect)
        {
            return null;
        }

        JArray middle = Middle(rect, canvas);
        return new JObject
        {
            ["kind"] = control.GetType().Name,
            ["path"] = Path(control.transform),
            ["text"] = string.Join(" ", control.GetComponentsInChildren<TMP_Text>().Where(IsSeen).Select(text => text.text)),
            ["at"] = middle,
            ["usable"] = control.IsInteractable(),
            // Whether a click there would reach it, rather than something in front of it.
            ["onTop"] = IsOnTop(control, middle),
        };
    }

    /// <summary>The middle of a control in pixels from the top left, as the mouse counts them.</summary>
    private static JArray Middle(RectTransform rect, Canvas canvas)
    {
        rect.GetWorldCorners(Corners);
        Camera camera = canvas.renderMode == RenderMode.ScreenSpaceOverlay ? null : canvas.worldCamera;
        Vector2 middle = RectTransformUtility.WorldToScreenPoint(camera, (Corners[0] + Corners[2]) / 2f);
        return new JArray(Mathf.RoundToInt(middle.x), Mathf.RoundToInt(Screen.height - middle.y));
    }

    /// <summary>
    /// Left, top, right and bottom of the letters in pixels from the top left. A text can be shorter than the space it
    /// has, or grow out of it.
    /// </summary>
    private static JArray Box(TMP_Text text)
    {
        Camera camera = text.canvas.renderMode == RenderMode.ScreenSpaceOverlay ? null : text.canvas.worldCamera;
        Bounds letters = text.textBounds;
        Vector2 one = RectTransformUtility.WorldToScreenPoint(camera, text.transform.TransformPoint(letters.min));
        Vector2 other = RectTransformUtility.WorldToScreenPoint(camera, text.transform.TransformPoint(letters.max));
        return new JArray(Mathf.RoundToInt(one.x), Mathf.RoundToInt(Screen.height - other.y), Mathf.RoundToInt(other.x),
            Mathf.RoundToInt(Screen.height - one.y));
    }

    private static bool IsSeen(TMP_Text text)
    {
        return text.isActiveAndEnabled && text.canvas != null && text.canvas.isActiveAndEnabled && !string.IsNullOrWhiteSpace(text.text)
            && text.color.a * text.canvasRenderer.GetAlpha() * text.canvasRenderer.GetInheritedAlpha() > 0.05f;
    }

    private static bool IsOnScreen(JObject found)
    {
        int x = (int)found["at"][0], y = (int)found["at"][1];
        return x >= 0 && y >= 0 && x < Screen.width && y < Screen.height;
    }

    private static bool IsOnTop(Selectable control, JArray middle)
    {
        if (EventSystem.current == null)
        {
            return false;
        }

        List<RaycastResult> hits = [];
        EventSystem.current.RaycastAll(new PointerEventData(EventSystem.current) { position = new Vector2((int)middle[0], Screen.height - (int)middle[1]) }, hits);
        return hits.Count > 0 && hits[0].gameObject.transform.IsChildOf(control.transform);
    }

    private static string Path(Transform transform)
    {
        return transform.parent != null ? $"{Path(transform.parent)}/{transform.name}" : transform.name;
    }
}
