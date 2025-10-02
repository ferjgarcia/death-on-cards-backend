import pytest
from app.websocket.manager import GameWebSocketManager
from unittest.mock import AsyncMock
from datetime import timedelta

@pytest.mark.asyncio
async def test_send_message_to_player_success():

    manager = GameWebSocketManager()

    # Creamos un fake websocket que podemos espiar
    fake_ws = AsyncMock()
    manager.active_connections = {1: {"player1": fake_ws}}

    # Llamamos a la función
    await manager.send_message_to_player({"msg": "hello"}, game_id=1, player_id="player1")

    # Verificamos que se llamó al método send_json del websocket
    fake_ws.send_json.assert_awaited_once_with({"msg": "hello"})

@pytest.mark.asyncio
async def test_send_message_to_player_nonexistent(caplog):

    manager = GameWebSocketManager()

    with caplog.at_level("WARNING"):
        await manager.send_message_to_player({"msg": "hello"}, game_id=1, player_id="ghost_player")
    
    assert "not found in game" in caplog.text



@pytest.mark.asyncio
async def test_notify_game_update_calls_broadcast(monkeypatch):

    manager = GameWebSocketManager()

    # Mockeamos broadcast_to_game para que podamos verificar que se llama
    fake_broadcast = AsyncMock()
    monkeypatch.setattr(manager, "broadcast_to_game", fake_broadcast)

    # Llamamos a notify_game_update
    game_state = {"players": ["p1", "p2"]}
    await manager.notify_game_update(game_id=1, game_state=game_state)

    # Verificamos que broadcast_to_game fue llamado con el mensaje correcto
    expected_message = {
        "type": "game_update",
        "game_id": 1,
        "game_state": game_state,
        "timestamp": None
    }
    fake_broadcast.assert_awaited_once_with(expected_message, 1)


@pytest.mark.asyncio
async def test_broadcast_to_game_error():
    manager = GameWebSocketManager()

    class BadWebSocket:
        async def send_json(self, msg):
            raise RuntimeError("fail!")

    manager.active_connections = {1: {"player1": BadWebSocket()}}
    await manager.broadcast_to_game({"msg": "hi"}, game_id=1)
    
@pytest.mark.asyncio
async def test_notify_game_start_calls_broadcast(monkeypatch):

    manager = GameWebSocketManager()

    # Mockeamos broadcast_to_game para que podamos verificar que se llama
    fake_broadcast = AsyncMock()
    monkeypatch.setattr(manager, "broadcast_to_game", fake_broadcast)

    # Llamamos a notify_game_start
    game_state = {"players": ["p1", "p2"]}
    await manager.notify_game_start(game_id=1, game_state=game_state)

    # Verificamos que broadcast_to_game fue llamado con el mensaje correcto
    expected_message = {
        "type": "game_start",
        "game_id": 1,
        "game_state": game_state,
        "timestamp": None
    }
    fake_broadcast.assert_awaited_once_with(expected_message, 1)