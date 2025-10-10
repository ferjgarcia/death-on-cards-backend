# tests/test_End_Turn.py
import pytest
from datetime import datetime, timedelta, timezone
from jose import jwt
from unittest.mock import patch
from settings import SECRET_KEY, ALGORITHM

def create_token(player_id, game_id, exp=None):
    payload = {"sub": str(player_id), "game_id": str(game_id)}
    if exp:
        payload["exp"] = exp
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

def post_end_turn(client, token):
    return client.post("/games/EndTurn", headers={"Authorization": f"Bearer {token}"})


def test_end_turn_success(client, in_progress_game_in_db):
    game = in_progress_game_in_db
    player1 = game.player[0]
    player2 = game.player[1]
    
    game.current_turn = player1.id
    game.status = "IN_PROGRESS"
    game.db.commit() if hasattr(game, "db") else None

    token = create_token(player1.id, game.id)
    response = post_end_turn(client, token)

    assert response.status_code == 200
    data = response.json()
    assert data["next_player_id"] == player2.id
    assert data["game_id"] == game.id

def test_end_turn_wrong_turn(client, in_progress_game_in_db):
    game = in_progress_game_in_db
    player1 = game.player[0]
    player2 = game.player[1]

    game.current_turn = player1.id
    game.status = "IN_PROGRESS"
    game.db.commit() if hasattr(game, "db") else None

    token = create_token(player2.id, game.id)
    response = post_end_turn(client, token)

    assert response.status_code == 403
    assert response.json()["detail"] == "Not your turn"

def test_end_turn_player_not_in_game(client, in_progress_game_in_db):
    game = in_progress_game_in_db
    game.status = "IN_PROGRESS"
    game.db.commit() if hasattr(game, "db") else None

    token = create_token(9999, game.id)
    response = post_end_turn(client, token)

    assert response.status_code in [403, 404]

def test_end_turn_game_not_found(client):
    token = create_token(1, 9999)
    response = post_end_turn(client, token)
    assert response.status_code == 404

def test_end_turn_game_not_active(client, full_game_in_db):
    game = full_game_in_db  
    player = game.player[0]

    token = create_token(player.id, game.id)
    response = post_end_turn(client, token)

    assert response.status_code == 409
    assert response.json()["detail"] == "Game not active"

def test_end_turn_invalid_token_format(client):
    response = post_end_turn(client, "invalidtoken")
    assert response.status_code == 401

def test_end_turn_invalid_token_corrupt(client, in_progress_game_in_db):
    game = in_progress_game_in_db
    player = game.player[0]

    token = create_token(player.id, game.id) + "corrupt"
    response = post_end_turn(client, token)

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid token"

def test_end_turn_expired_token(client):
    expired_time = datetime.now(timezone.utc) - timedelta(seconds=10)
    token = create_token(1, 1, exp=expired_time)

    response = post_end_turn(client, token)
    assert response.status_code == 401
    assert response.json()["detail"] == "Token has expired"

def test_end_turn_internal_server_error(client):
    valid_token = create_token(1, 1)

    with patch("app.game.endpoints.GameService.end_turn", side_effect=Exception("DB crash")):
        response = post_end_turn(client, valid_token)

    assert response.status_code == 500
    assert response.json()["detail"] == "Internal server error"

