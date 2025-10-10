# tests/test_End_Turn.py
import pytest
from fastapi.testclient import TestClient
from main import app
from app.models.db import get_db
from sqlalchemy.orm import Session
from app.game.models import Game
from app.player.models import Player
from app.game.services import GameService
from datetime import date, datetime, timedelta, timezone
from jose import jwt
from settings import SECRET_KEY, ALGORITHM
from unittest.mock import patch


@pytest.fixture
def db_session():
    db: Session = next(get_db())
    yield db

@pytest.fixture
def setup_game(db_session):
    service = GameService(db_session)
    game_id = service.create_game("Test Game", max_players=2)
    
    player1 = Player(name="Host", avatar_id=1, is_host=True, birthday=date(2000, 1, 1), game_id=game_id)
    player2 = Player(name="Player2", avatar_id=1, is_host=False, birthday=date(2000, 12, 31), game_id=game_id)
    db_session.add_all([player1, player2])
    db_session.commit()
    
    db_session.refresh(player1)
    db_session.refresh(player2)

    return {
        "game_id": game_id,
        "player1_id": player1.id,
        "player2_id": player2.id
    }

def create_token(player_id, game_id):
    return jwt.encode({"sub": str(player_id), "game_id": str(game_id)}, SECRET_KEY, algorithm=ALGORITHM)

client = TestClient(app)

def test_end_turn_success(setup_game):
    game_id = setup_game["game_id"]
    player1_id = setup_game["player1_id"]
    player2_id = setup_game["player2_id"]

    service = GameService(next(get_db()))
    game = service.get_info_game(game_id)
    game.current_turn = player1_id
    game.status = "IN_PROGRESS"
    service.db.commit()

    token = create_token(player1_id, game_id)

    response = client.post("/games/EndTurn", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    data = response.json()
    assert data["next_player_id"] == player2_id
    assert data["game_id"] == game_id

def test_end_turn_wrong_turn(setup_game):
    game_id = setup_game["game_id"]
    player1_id = setup_game["player1_id"]
    player2_id = setup_game["player2_id"]

    service = GameService(next(get_db()))
    game = service.get_info_game(game_id)
    game.current_turn = player1_id
    game.status = "IN_PROGRESS"
    service.db.commit()

    token = create_token(player2_id, game_id)
    response = client.post("/games/EndTurn", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403
    assert response.json()["detail"] == "Not your turn"

def test_end_turn_player_not_in_game(setup_game):
    game_id = setup_game["game_id"]

    service = GameService(next(get_db()))
    game = service.get_info_game(game_id)
    game.status = "IN_PROGRESS"
    service.db.commit()

    token = create_token(9999, game_id)
    response = client.post("/games/EndTurn", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403 or response.status_code == 404

def test_end_turn_game_not_found():

    token = create_token(1, 9999)
    response = client.post("/games/EndTurn", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 404

def test_end_turn_game_not_active(setup_game):
    game_id = setup_game["game_id"]
    player1_id = setup_game["player1_id"]
    token = create_token(player1_id, game_id)

    response = client.post("/games/EndTurn", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 409
    assert response.json()["detail"] == "Game not active"

def test_end_turn_invalid_token(setup_game):

    response = client.post("/games/EndTurn", headers={"Authorization": "Bearer invalidtoken"})
    assert response.status_code == 401

def test_end_turn_invalid_token(setup_game):
    game_id = setup_game["game_id"]
    player1_id = setup_game["player1_id"]
    token = create_token(player1_id, game_id) + "corrupt"

    response = client.post("/games/EndTurn", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid token"

def test_end_turn_expired_token():
    expired_time = datetime.now(timezone.utc) - timedelta(seconds=10)
    token = jwt.encode(
        {"sub": "1", "game_id": "1", "exp": expired_time},
        SECRET_KEY,
        algorithm=ALGORITHM
    )

    response = client.post(
        "/games/EndTurn",
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Token has expired"

def test_end_turn_internal_server_error(monkeypatch):
    valid_token = jwt.encode(
        {"sub": "1", "game_id": "1"},
        SECRET_KEY,
        algorithm=ALGORITHM
    )

    with patch("app.game.endpoints.GameService.end_turn", side_effect=Exception("DB crash")):
        response = client.post(
            "/games/EndTurn",
            headers={"Authorization": f"Bearer {valid_token}"}
        )

    assert response.status_code == 500
    assert response.json()["detail"] == "Internal server error"

