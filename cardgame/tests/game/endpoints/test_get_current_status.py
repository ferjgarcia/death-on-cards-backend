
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
    
# def test_verify_game_state_content(incomplete_game_in_db, client, db_session):
#     """
#     Tests the detailed content returned by the /games/status endpoint 
#     to ensure it precisely matches the structure generated by 
#     create_response_game_current_state after a game has started.
    
#     This test verifies:
#     1. The presence and type of all required root keys.
#     2. The visibility and count of the ACTOR's hand and secret cards.
#     3. The detailed structure of the public 'players' list, including the 'set' key.
#     4. The presence of discard and deck count data.
#     """
#     game_id = incomplete_game_in_db.id
    
#     # 1. Create two players
#     # Player 1 (Host)
#     player_data_1 = {"name": "HostPlayer", "avatar_id": 1, "birthday": "2000-01-01"}
#     response_1 = client.post("/player/", json=player_data_1, params={"game_id": game_id})
#     host_token = response_1.json()["token"]
#     player_1_id = response_1.json()["player"][0]["id"]
    
#     # Player 2 (Actor) - We will use this player's token to check the state
#     player_data_2 = {"name": "ActorPlayer", "avatar_id": 2, "birthday": "2000-02-02"}
#     response_2 = client.post("/player/", json=player_data_2, params={"game_id": game_id})
#     actor_token = response_2.json()["token"]
#     player_2_id = response_2.json()["player"][0]["id"]
    
#     # 2. Start the game
#     # This action distributes cards, sets current_turn, and performs the first discard.
#     response_start = client.post(
#         "/games/start", headers={"Authorization": f"Bearer {host_token}"}
#     )
#     assert response_start.status_code == 200
    
#     # 3. Get the game status as the Actor (Player 2)
#     response_status = client.get(
#         f"/games/status",
#         headers={"Authorization": f"Bearer {actor_token}"}
#     )
    
#     assert response_status.status_code == 200
#     data = response_status.json()
    
#     # --- Detailed Assertions based on create_response_game_current_state structure ---
    
#     # 1. Verify Core Keys and Types
#     expected_root_keys = {
#         "num_players", "players", "current_turn_player", "actor_hand_cards", 
#         "actor_secret_cards", "top_discard_card", "deck_count"
#     }
#     assert set(data.keys()) == expected_root_keys
    
#     assert isinstance(data["num_players"], int)
#     assert data["num_players"] == 2
    
#     assert isinstance(data["deck_count"], int)
#     assert data["deck_count"] > 0 # Must be > 0 after distribution
    
#     # 2. Verify Actor's Private Information (Hand and Secret)
#     # After starting, the actor must have cards in hand and in secret
#     assert isinstance(data["actor_hand_cards"], list)
#     assert len(data["actor_hand_cards"]) > 0 
    
#     assert isinstance(data["actor_secret_cards"], list)
#     assert len(data["actor_secret_cards"]) > 0 
    
#     # 3. Verify Public/Shared Card Information
#     # print(data["top_discard_card"])
#     assert data["top_discard_card"] is None
    
#     # assert isinstance(data["top_discard_card"], dict)
    
#     # 4. Verify 'current_turn_player' structure
#     current_turn = data["current_turn_player"]
#     assert current_turn is not None
#     assert isinstance(current_turn["id"], int)
#     assert isinstance(current_turn["name"], str)
#     assert current_turn["id"] in [player_1_id, player_2_id]

#     # 5. Verify 'players' list structure (public data for all players)
#     assert isinstance(data["players"], list)
#     assert len(data["players"]) == 2
    
#     # Define expected player structure
#     expected_player_keys = {"id", "name", "is_host", "avatar_id", "set"}
    
#     for player_info in data["players"]:
#         assert set(player_info.keys()) == expected_player_keys
        
#         # 'set' must be a list of cards (empty in this initial state)
#         assert isinstance(player_info["set"], list)
#         assert len(player_info["set"]) == 0
        
#         # Verify specific player data
#         if player_info["id"] == player_1_id:
#             assert player_info["name"] == "HostPlayer"
#             assert player_info["is_host"] is True
#         elif player_info["id"] == player_2_id:
#             assert player_info["name"] == "ActorPlayer"
#             assert player_info["is_host"] is False
            
