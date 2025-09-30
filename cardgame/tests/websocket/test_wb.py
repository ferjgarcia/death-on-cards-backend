import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from datetime import datetime, timedelta, timezone
from jose import jwt
from datetime import timedelta

from settings import SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_MINUTES

from main import app

# Create a instance for clients tests
client = TestClient(app)

def create_test_token(player_id: str, game_id: int, expires_delta: timedelta = None) -> str:
    """
    Helper to directly create test tokens using jose.jwt.
    """
    if expires_delta is None:
        expires_delta = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        
    expire = datetime.now(timezone.utc) + expires_delta
    to_encode = {
        "sub": player_id,
        "game_id": game_id,
        "exp": expire
    }
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

# ================================================================ #

def test_websocket_rejects_invalid_token():
    """Verifies that a connection with a fake token is rejected."""
    invalid_token = "un_token_falso_y_malo"
    
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(f"/ws/{invalid_token}"):
            pass  # The connection should fail here
    
    assert exc_info.value.code == 4001

def test_websocket_rejects_expired_token():
    """Verifies that a connection with an expired token is rejected."""
    expired_token = create_test_token(
        player_id="player1", 
        game_id=30, 
        expires_delta=timedelta(minutes=-5)
    )
    
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(f"/ws/{expired_token}"):
            pass
            
    assert exc_info.value.code == 4001

# =================================================================
# == Integration Test: HTTP Endpoint -> WebSocket Notification ==
# =================================================================

def test_create_player_notifies_existing_clients(client, game_in_db):
    """
    Verifies that when creating a player (P2) via HTTP, an already connected player (P1)
    receives the 'player_joined' notification via WebSocket.
    """
    game_id = game_in_db.id

    # --- ARRANGE: Prepare the scenario ---
    
    # 1. Create Player1 (the "listener") via HTTP to get a valid token
    player1_data = {"name": "Listener", "avatar_id": 1, "birthday": "2000-01-01"}
    response_p1 = client.post(
        f"/player/?game_id={game_id}",
        json=player1_data
    )
    assert response_p1.status_code == 201
    token1 = response_p1.json()["token"]

    # 2. Connect Player1 to the WebSocket so they remain listening
    with client.websocket_connect(f"/ws/{token1}") as listener_websocket:
        # --- ACT: Perform the main action ---
        
        # 3. A new player (P2) joins the game via HTTP
        player2_data = {"name": "Newcomer", "avatar_id": 2, "birthday": "2000-02-02"}
        response_p2 = client.post(
            f"/player/?game_id={game_id}",
            json=player2_data
        )
        assert response_p2.status_code == 201
        
        # --- ASSERT: Verify the result ---
        
        # 4. The listener (P1) must have received the notification that P2 joined.
        notification = listener_websocket.receive_json()
        
        # Verify the notification content
        assert notification["type"] == "player_joined"
        assert notification["game_id"] == game_id
        
        # Verify the new player data
        assert notification["player"]["name"] == "Newcomer"
        
        # Verify that the game state now includes 2 players
        assert len(notification["game_state"]["players"]) == 2

def test_websocket_missing_fields_token():
    # Token que decodifica pero no tiene game_id
    incomplete_payload_token = jwt.encode({"sub": "player1"}, SECRET_KEY, algorithm=ALGORITHM)
    
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws/{incomplete_payload_token}"):
            pass

def test_websocket_disconnect_calls_manager(game_in_db):
    """
    Test que cubre la desconexión de un WebSocket sin depender de /player/ endpoint.
    """
    # --- 1. Crear un token "fake" válido ---
    token = create_test_token(
        player_id="Temp",       
        game_id=game_in_db.id, 
        expires_delta=timedelta(minutes=5)
    )

    with client.websocket_connect(f"/ws/{token}") as websocket:
        websocket.close()

def test_websocket_broadcast_message(game_in_db):
    token = create_test_token(player_id="Temp", game_id=game_in_db.id)
    
    with client.websocket_connect(f"/ws/{token}") as websocket:

        websocket.send_json({"text": "HI EVERYBODY!!!"})
