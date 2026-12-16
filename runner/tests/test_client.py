"""Tests for talking to the mod in the game."""

import pytest
from conftest import Serve

from valheim_devharness.client import Client, CommandError


def test_sends_the_token_and_returns_the_result(serve: Serve) -> None:
    """Each command is numbered and carries the session's token."""
    port = serve(lambda request: {"id": request["id"], "ok": True, "result": request})

    with Client(port, "secret", timeout=5) as client:
        client.send("status")
        request = client.send("press", key="E")

    assert request == {"id": 2, "token": "secret", "command": "press", "args": {"key": "E"}}


def test_a_refused_command_raises_the_reason(serve: Serve) -> None:
    """The reason the mod gives is the error's text."""
    port = serve(lambda request: {"id": request["id"], "ok": False, "error": "There's no command x."})

    with Client(port, "secret", timeout=5) as client, pytest.raises(CommandError, match="no command x"):
        client.send("x")


def test_a_game_that_closes_is_a_connection_error(serve: Serve) -> None:
    """A game that hangs up isn't taken for an answer."""
    with Client(serve(lambda _: None), "secret", timeout=5) as client, pytest.raises(ConnectionError):
        client.send("status")
