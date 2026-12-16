import json
import socket
import threading
from collections.abc import Callable, Iterator

import pytest

from devharness.client import Client, CommandError

Game = Callable[[dict], dict | None]


@pytest.fixture
def serve() -> Iterator[Callable[[Game], int]]:
    """Stand in for the game: answer each line with what the test's function returns, or hang up on None."""
    listeners = []

    def start(answer: Game) -> int:
        listener = socket.create_server(("127.0.0.1", 0))
        listeners.append(listener)

        def talk() -> None:
            connection, _ = listener.accept()
            with connection, connection.makefile("rw", encoding="utf-8", newline="\n") as lines:
                for line in lines:
                    reply = answer(json.loads(line))
                    if reply is None:
                        return
                    lines.write(json.dumps(reply) + "\n")
                    lines.flush()

        threading.Thread(target=talk, daemon=True).start()
        return int(listener.getsockname()[1])

    yield start
    for listener in listeners:
        listener.close()


def test_sends_the_token_and_returns_the_result(serve: Callable[[Game], int]) -> None:
    port = serve(lambda request: {"id": request["id"], "ok": True, "result": request})

    with Client(port, "secret", timeout=5) as client:
        client.send("status")
        request = client.send("press", key="E")

    assert request == {"id": 2, "token": "secret", "command": "press", "args": {"key": "E"}}


def test_a_refused_command_raises_the_reason(serve: Callable[[Game], int]) -> None:
    port = serve(lambda request: {"id": request["id"], "ok": False, "error": "There's no command x."})

    with Client(port, "secret", timeout=5) as client, pytest.raises(CommandError, match="no command x"):
        client.send("x")


def test_a_game_that_closes_is_a_connection_error(serve: Callable[[Game], int]) -> None:
    with Client(serve(lambda _: None), "secret", timeout=5) as client, pytest.raises(ConnectionError):
        client.send("status")
