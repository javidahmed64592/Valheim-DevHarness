"""Talks to the DevHarness mod inside the game."""

import json
import socket
from typing import Any

from valheim_devharness.places import HarnessError


class CommandError(HarnessError):
    """The game answered, but refused the command or failed at it."""


class Client:
    """One connection to the game. Every command is a line of JSON, and so is its answer."""

    def __init__(self, port: int, token: str, timeout: float = 30) -> None:
        """Connect to the game on this computer; raises OSError while it isn't listening yet."""
        self._token = token
        self._id = 0
        self._socket = socket.create_connection(("127.0.0.1", port), timeout)
        self._lines = self._socket.makefile("r", encoding="utf-8", newline="\n")

    def __enter__(self) -> "Client":
        """Use the client as a context manager."""
        return self

    def __exit__(self, *_: object) -> None:
        """Hang up."""
        self.close()

    def close(self) -> None:
        """Hang up."""
        self._lines.close()
        self._socket.close()

    def send(self, command: str, **args: Any) -> Any:  # noqa: ANN401
        """Run a command in the game and return its result."""
        self._id += 1
        request = {"id": self._id, "token": self._token, "command": command, "args": args}
        self._socket.sendall(json.dumps(request).encode() + b"\n")
        line = self._lines.readline()
        if not line:
            msg = "The game closed the connection."
            raise ConnectionError(msg)
        answer = json.loads(line)
        if not answer["ok"]:
            raise CommandError(answer["error"])
        return answer["result"]
