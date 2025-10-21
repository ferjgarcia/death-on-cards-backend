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
    
@pytest.mark.asyncio
async def test_connect_and_disconnect_logic():
    """
    Verifica la conexión, almacenamiento y lógica de desconexión, 
    incluyendo la limpieza de la sala de juego.
    """
    manager = GameWebSocketManager()
    fake_ws1 = AsyncMock()
    fake_ws2 = AsyncMock()

    # 1. Connect player1 to game 1 (Cubre lógica de 'connect')
    await manager.connect(fake_ws1, game_id=100, player_id="p1")
    assert 100 in manager.active_connections
    assert "p1" in manager.active_connections[100]
    fake_ws1.accept.assert_awaited_once()

    # 2. Connect player2 to game 1
    await manager.connect(fake_ws2, game_id=100, player_id="p2")

    # 3. Disconnect player1
    manager.disconnect(game_id=100, player_id="p1")
    assert "p1" not in manager.active_connections[100]
    assert 100 in manager.active_connections # La sala sigue activa

    # 4. Disconnect player2 (Dispara la limpieza de sala, cubriendo líneas 99-100)
    manager.disconnect(game_id=100, player_id="p2")
    assert 100 not in manager.active_connections # La sala debe desaparecer

    # 5. Intentar desconectar un jugador que no existe (Cubre la rama 'if player_id in active_connections')
    manager.disconnect(game_id=100, player_id="p_ghost")


@pytest.mark.asyncio
async def test_notify_player_joined_calls_broadcast(monkeypatch):
    """Verifica que notify_player_joined utiliza broadcast_to_game correctamente."""
    manager = GameWebSocketManager()
    fake_broadcast = AsyncMock()
    monkeypatch.setattr(manager, "broadcast_to_game", fake_broadcast)

    player_data = {"id": 2, "name": "Jane"}
    game_state = {"status": "CREATED"}
    await manager.notify_player_joined(game_id=2, player_data=player_data, game_state=game_state)

    expected_message = {
        "type": "player_joined",
        "game_id": 2,
        "player": player_data,
        "game_state": game_state,
        "timestamp": None
    }
    fake_broadcast.assert_awaited_once_with(expected_message, 2)


@pytest.mark.asyncio
async def test_notify_cards_dealt_calls_broadcast(monkeypatch):
    """Verifica que notify_cards_dealt utiliza broadcast_to_game correctamente."""
    manager = GameWebSocketManager()
    fake_broadcast = AsyncMock()
    monkeypatch.setattr(manager, "broadcast_to_game", fake_broadcast)

    await manager.notify_cards_dealt(game_id=3)

    expected_message = {
        "event": "cards_dealt",
        "game_id": 3,
        "message": "The initial card distribution is complete."
    }
    fake_broadcast.assert_awaited_once_with(expected_message, 3)


@pytest.mark.asyncio
async def test_notify_cards_discard_calls_broadcast(monkeypatch):
    """Verifica que notify_cards_discard utiliza broadcast_to_game correctamente."""
    manager = GameWebSocketManager()
    fake_broadcast = AsyncMock()
    monkeypatch.setattr(manager, "broadcast_to_game", fake_broadcast)

    await manager.notify_cards_discard(game_id=4, player_id=10, player_name="Mike", amount=2)

    expected_message = {
        "type": "notify",
        "description": "discard_card",
        "player_id": 10,
        "player_name": "Mike",
        "amount": 2
    }
    fake_broadcast.assert_awaited_once_with(expected_message, 4)


@pytest.mark.asyncio
async def test_broadcast_to_game_success():
    """Verifica que el broadcast envía mensajes a múltiples jugadores de una sala."""
    manager = GameWebSocketManager()
    fake_ws1 = AsyncMock()
    fake_ws2 = AsyncMock()
    
    manager.active_connections = {
        10: {
            "pA": fake_ws1, 
            "pB": fake_ws2
        }
    }
    
    message = {"event": "test"}
    await manager.broadcast_to_game(message, game_id=10)
    
    fake_ws1.send_json.assert_awaited_once_with(message)
    fake_ws2.send_json.assert_awaited_once_with(message)
    
@pytest.mark.asyncio
async def test_broadcast_to_nonexistent_game():
    """Verifica que no ocurre un error al intentar hacer broadcast a una sala que no existe."""
    manager = GameWebSocketManager()
    # La prueba debe completar sin excepción
    await manager.broadcast_to_game({"msg": "test"}, game_id=999) 
    # No hay aserciones de llamada porque no hay websockets activos, pero la función no debe fallar.