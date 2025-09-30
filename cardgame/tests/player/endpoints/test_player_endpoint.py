import pytest
from fastapi.testclient import TestClient
from main import app
from settings import SECRET_KEY, ALGORITHM
from jose import jwt
import logging

client = TestClient(app)

def test_create_first_player(game_in_db, client):
    """The first player added should be the host/owner."""
    player_data = {
        "name": "Alice",
        "avatar_id": 1,
        "birthday": "2000-01-01"
    }
    
    response = client.post(
        "/player/",
        json=player_data,
        params={"game_id": game_in_db.id}
    )
    
    assert response.status_code == 201
    
    # --- New assertions start here ---
    data = response.json()

    # 1. Verify the general structure of the response (the game)
    assert "id" in data
    assert data["id"] == game_in_db.id
    assert "player" in data
    
    # 2. Verify the player list
    players_list = data["player"]
    assert isinstance(players_list, list)
    assert len(players_list) == 1

    # 3. Verify the data of the first and only player in the list
    first_player = players_list[0]
    assert first_player["name"] == "Alice"
    assert first_player["is_host"] is True

def test_create_second_player_is_not_host(game_in_db, client):
    """The second player added should NOT be the host."""
    # 1. Create the first player (Alice)
    client.post(
        "/player/",
        json={"name": "Profesora Laura", "avatar_id": 1, "birthday": "1980-01-01"},
        params={"game_id": game_in_db.id}
    )

    # 2. Create the second player (Bob)
    response = client.post(
        "/player/",
        json={"name": "Pepe", "avatar_id": 2, "birthday": "2000-02-02"},
        params={"game_id": game_in_db.id}
    )

    # 3. Verify the final state
    assert response.status_code == 201
    data = response.json()
    
    assert len(data["player"]) == 2 # Now there should be two players
    
    # Verify the second player's data
    bob_data = data["player"][1]
    assert bob_data["name"] == "Pepe"
    assert bob_data["is_host"] is False
    
def test_join_nonexistent_game_fails(client):
    """Attempting to join a non-existent game should return a 404 error."""
    player_data = {"name": "Charlie", "avatar_id": 3, "birthday": "2000-03-03"}
    
    response = client.post(
        "/player/",
        json=player_data,
        params={"game_id": 9999} # An ID that surely does not exist
    )
    
    assert response.status_code == 404
    assert response.json()["detail"] == "Game not found after player creation"
    
def test_join_full_game_fails(full_game_in_db, client):
    """Attempting to join a full game should fail."""
    player_data = {"name": "David", "avatar_id": 4, "birthday": "2000-04-04"}
    
    response = client.post(
        "/player/",
        json=player_data,
        params={"game_id": full_game_in_db.id}
    )
    
    # The error code could be 400 (Bad Request) or 409 (Conflict)
    assert response.status_code == 400 
    assert "full" in response.json()["detail"]
    
def test_join_in_progress_game_fails(in_progress_game_in_db, client):
    """Attempting to join an in-progress game should fail."""
    player_data = {"name": "Eva", "avatar_id": 5, "birthday": "2000-05-05"}
    
    response = client.post(
        "/player/",
        json=player_data,
        params={"game_id": in_progress_game_in_db.id}
    )
    
    assert response.status_code == 400 
    assert "in progress" in response.json()["detail"]


def test_create_player_response_includes_valid_format_token(game_in_db, client):
    """Verifies that the player creation response includes a token with JWT format."""
    player_data = {"name": "Carlos", "avatar_id": 3, "birthday": "2000-03-03"}
    
    response = client.post(
        "/player/",
        json=player_data,
        params={"game_id": game_in_db.id}
    )
    
    assert response.status_code == 201
    data = response.json()

    # 1. Verify that the 'token' key exists in the response
    assert "token" in data
    
    token = data["token"]
    
    # 2. Verify that the token is a non-empty string
    assert isinstance(token, str)
    assert len(token) > 0
    
    # 3. Verify that it has the format of a JWT (three parts separated by dots)
    assert token.count('.') == 2
    
def test_token_contains_correct_player_and_game_info(game_in_db, client):
    """Decodes the token and verifies that it contains the correct player_id and game_id."""
    player_data = {"name": "Diana", "avatar_id": 4, "birthday": "2000-04-04"}
    
    response = client.post(
        "/player/",
        json=player_data,
        params={"game_id": game_in_db.id}
    )
    assert response.status_code == 201
    data = response.json()
    token = data["token"]

    # 1. Decode the token.
    # jwt.decode automatically verifies the signature and expiration date.
    # If something fails (invalid signature, expired token), it will raise an exception and the test will fail.
    payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    
    # 2. Verify the content (the "claims")
    # Get the ID of the newly created player from the API response
    created_player_id = data["player"][0]["id"]
    
    # The 'sub' (subject) of the token must be the player ID
    assert payload["sub"] == str(created_player_id)
    
    # The 'game_id' of the token must be the ID of the game joined
    assert payload["game_id"] == game_in_db.id
    
    # Verify that it has an expiration date
    assert "exp" in payload

def test_create_player_succeeds_when_websocket_fails(client, game_in_db, monkeypatch, caplog):
    """
    Verify that the create_player endpoint is working correctly (returns 201)
    even if the WebSocket notification throws an exception.
    """
    # --- ARRANGE ---

    # 1. We create our "stunt double" that always fails.
    def mock_notify_player_joined_that_fails(*args, **kwargs):
        """This function will replace the real one and throw an error."""
        raise RuntimeError("Simulated WebSocket Connection Error")

    # 2. We use monkeypatch to replace the real method with our double.
    # Make sure the string path is correct for your project.
    # It is the path to the 'websocket_manager' instance that your player endpoint imports.

    monkeypatch.setattr(
        "app.player.endpoints.websocket_manager.notify_player_joined", 
        mock_notify_player_joined_that_fails
    )
    
    # 3. We configure the log recorder to capture errors.
    caplog.set_level(logging.ERROR)
    
    player_data = {"name": "ResilientPlayer", "avatar_id": 2, "birthday": "2000-01-01"}

    # --- ACT ---
    
    # 4. We execute the request. It is expected to call our fake method.
    response = client.post(
        f"/player/?game_id={game_in_db.id}",
        json=player_data
    )

    # --- ASSERT ---

    # 5. The most important assertion: the HTTP request was successful.
    assert response.status_code == 201
    
    # 6. We verify that the error we simulated was logged.
    assert "Error sending WebSocket notification" in caplog.text
    assert "Simulated WebSocket Connection Error" in caplog.text
