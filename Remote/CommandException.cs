using System;

namespace DevHarness.Remote;

/// <summary>A command that can't be done, with the reason to send back.</summary>
internal sealed class CommandException(string message) : Exception(message);
