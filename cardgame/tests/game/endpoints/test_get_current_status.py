
"""Tests for the /games/status endpoint."""
from conftest import client, db_session, game_in_db

def test_get_current_status(game_in_db, client):
    """Tests the /games/status endpoint."""
    player_data = {"name": "Alice", "avatar_id": 1, "birthday": "2000-01-01"}
    response = client.post("/player/", json=player_data, params={"game_id": game_in_db.id})
    token = response.json()["token"]
    
    response = client.get(
        f"/games/status",
        headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200
    
def test_get_current_status_game_in_progress(incomplete_game_in_db, client):
        """Tests the /games/status endpoint for a game in progress."""
        # First, create a player to get a valid token
        player_data = {"name": "Bob", "avatar_id": 2, "birthday": "2000-02-02"}
        
        response = client.post(
            "/player/",
            json=player_data,
            params={"game_id": incomplete_game_in_db.id}
        )
        
        assert response.status_code == 201
        host_token = response.json()["token"]
        
        # Create a second player, where the birthday is close to Agatha's birthday
        player_data2 = {"name": "Charlie", "avatar_id": 3, "birthday": "2000-09-17"}
        response = client.post(
            "/player/",
            json=player_data2,
            params={"game_id": incomplete_game_in_db.id}
        )
        assert response.status_code == 201
        token2 = response.json()["token"]
        
        response = client.post(
            "/games/start", headers={"Authorization": f"Bearer {host_token}"}
        )
        
        assert response.status_code == 200
        assert response.json() == {"message": "Game started successfully"}
        
        
        response = client.get(
            f"/games/status",
            headers={"Authorization": f"Bearer {token2}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify the structure of the response
        assert "num_players" in data
        assert "players" in data
        assert "current_turn_player" in data
        assert "actor_hand_cards" in data
        assert "actor_secret_cards" in data
        assert "top_discard_card" in data
        
        # Since three players exist, num_players should be 3
        assert data["num_players"] == 2
        assert len(data["players"]) == 2
        assert data["current_turn_player"]["id"] == 2  # current_turn should be set to player with ID 2

def test_get_current_status_invalid_token(client):
    """Tests the /games/status endpoint with an invalid token."""
    response = client.get(
        "/games/status",
        headers={"Authorization": "Bearer invalid_token"}
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid token"

def test_get_current_status_game_not_found(client):
    """Tests the /games/status endpoint for a game that doesn't exist."""
    token_data = {"sub": "1", "game_id": 9999}  # Assuming game_id 9999 does not exist
    
    from jose import jwt
    from settings import SECRET_KEY, ALGORITHM
    
    token = jwt.encode(token_data, SECRET_KEY, algorithm=ALGORITHM) 
    response = client.get(
        "/games/status",
        headers={"Authorization": f"Bearer {token}"}
    )
    print(response.json())
    assert response.status_code == 404
    assert response.json()["detail"] == "Game not found"

def test_get_current_status_player_not_in_game(game_in_db, client):
    """Tests that a player from one game cannot get the status of another game."""
    other_game_data = {"name": "Other Game", "max_players": 4}
    response = client.post("/games/", json=other_game_data)
    other_game_id = response.json()["game_id"]
    
    player_data = {"name": "Eve", "avatar_id": 5, "birthday": "2000-05-05"}
    response = client.post("/player/", json=player_data, params={"game_id": game_in_db.id})
    assert response.status_code == 201
    player_id = response.json()["player"][0]["id"]
    
    token_data = {"sub": str(player_id), "game_id": other_game_id}  
    from jose import jwt
    from settings import SECRET_KEY, ALGORITHM
    token_fake = jwt.encode(token_data, SECRET_KEY, algorithm=ALGORITHM)
    
    response = client.get(
        "/games/status",
        headers={"Authorization": f"Bearer {token_fake}"}
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Player not found in this game"

    
def test_get_current_status_player_id_none(game_in_db, client):
    """Tests the /games/status endpoint with a token missing the player ID."""
    from jose import jwt
    from app.game.endpoints import SECRET_KEY, ALGORITHM
    
    payload = {"some_other_claim": "value"}
    token_missing_player_id = jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)
    
    response = client.get(
        f"/games/status",
        headers={"Authorization": f"Bearer {token_missing_player_id}"}
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid token: no player ID or game ID"