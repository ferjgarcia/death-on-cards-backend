import pytest
from fastapi.testclient import TestClient
from fastapi import HTTPException
from unittest.mock import MagicMock, patch
from datetime import date
from typing import List, Dict, Any
from app.card.models import Card

from main import app
from app.models.db import get_db
from app.player.services import SECRET_KEY, ALGORITHM
from app.game.dtos import GameStatus
from app.websocket.manager import websocket_manager
from sqlalchemy.orm import Session
from app.game.models import Game
from jose import jwt as jose_jwt, JWTError
from app.player.services import SECRET_KEY, ALGORITHM

GAME_START_URL = "/games/start"
CARDS_PER_PLAYER = 6
FULL_DECK_SIZE = 62
NOT_SO_FAST_NAME = "Not so fast..."
REGULAR_CARDS_COUNT = CARDS_PER_PLAYER - 1  # 5
CARDS_URL = "/cards"


class TestStartGame:

    def test_start_game_success(
        self, client: TestClient, db_session: Session, game_in_db: Game
    ):
        """
        Verifies that a game successfully starts (200 OK) when the minimum number of players
        is met and the request is made by the host.
        It also checks for database status update and WebSocket notification.
        """

        player_data = {
            "name": "HostPlayer",
            "avatar_id": 1,
            "birthday": "2000-01-01",
        }

        response_player = client.post(
            "/player/", json=player_data, params={"game_id": game_in_db.id}
        )

        assert response_player.status_code == 201
        player_response_data = response_player.json()
        host_id = player_response_data["player"][0]["id"]
        host_token = player_response_data["token"]
        game_id = game_in_db.id

        client.post(
            "/player/",
            json={"name": "Player2", "avatar_id": 2, "birthday": "2000-01-02"},
            params={"game_id": game_in_db.id},
        )

        client.post(
            "/player/",
            json={"name": "Player3", "avatar_id": 3, "birthday": "2000-01-03"},
            params={"game_id": game_in_db.id},
        )

        valid_payload = {"sub": str(host_id), "game_id": game_id}

        with (
            patch("app.game.endpoints.jwt.decode", return_value=valid_payload),
            patch(
                "app.websocket.manager.websocket_manager.notify_game_start"
            ) as mock_notify,
        ):

            response = client.post(
                GAME_START_URL,
                headers={"Authorization": f"Bearer {host_token}"},
            )

            assert response.status_code == 200
            assert response.json() == {"message": "Game started successfully"}

            updated_game = (
                db_session.query(Game).filter(Game.id == game_id).first()
            )
            assert updated_game is not None
            assert updated_game.status == "IN_PROGRESS"
            mock_notify.assert_called_once()

            kwargs = mock_notify.call_args[1]
            assert kwargs["game_id"] == game_id
            assert kwargs["game_state"]["status"] == "IN_PROGRESS"

    def test_start_game_invalid_token(self, client: TestClient):
        """
        Verifies that the endpoint returns 401 Unauthorized when the provided
        Authorization header contains a non-decodable JWT.
        """

        with patch("app.game.endpoints.jwt.decode", side_effect=JWTError):
            response = client.post(
                GAME_START_URL, headers={"Authorization": "Bearer bad_token"}
            )

            assert response.status_code == 401
            assert response.json()["detail"] == "Invalid token"

    def test_start_game_not_host_fails(
        self, client: TestClient, db_session: Session, game_in_db: Game
    ):
        """
        Verifies that only the host can start the game (403 Forbidden).
        The game status must remain 'CREATED' afterwards.
        """

        client.post(
            "/player/",
            json={
                "name": "AliceHost",
                "avatar_id": 1,
                "birthday": "2000-01-01",
            },
            params={"game_id": game_in_db.id},
        )

        response_player_bob = client.post(
            "/player/",
            json={
                "name": "BobPlayer",
                "avatar_id": 2,
                "birthday": "2000-02-02",
            },
            params={"game_id": game_in_db.id},
        )

        bob_response_data = response_player_bob.json()
        bob_id = bob_response_data["player"][1]["id"]
        bob_token = bob_response_data["token"]
        game_id = game_in_db.id

        bob_payload = {"sub": str(bob_id), "game_id": game_id}

        with (
            patch("app.game.endpoints.jwt.decode", return_value=bob_payload),
            patch(
                "app.websocket.manager.websocket_manager.notify_game_start"
            ) as mock_notify,
        ):

            response = client.post(
                GAME_START_URL, headers={"Authorization": f"Bearer {bob_token}"}
            )

            # 5. ASSERTIONS
            assert response.status_code == 403
            assert (
                "Only the host can start the game" in response.json()["detail"]
            )

            updated_game = (
                db_session.query(Game).filter(Game.id == game_id).first()
            )
            assert updated_game.status == "CREATED"

            mock_notify.assert_not_called()

    def test_start_game_already_started_fails(
        self,
        client: TestClient,
        db_session: Session,
        in_progress_game_in_db: Game,
    ):
        """
        Verifies that attempting to start a game that is already 'IN_PROGRESS'
        returns a 409 Conflict error and does not change the game status.
        """
        game_id = in_progress_game_in_db.id
        host_id = in_progress_game_in_db.player[0].id

        host_token = jose_jwt.encode(
            {"sub": str(host_id), "game_id": game_id},
            SECRET_KEY,
            algorithm=ALGORITHM,
        )

        valid_payload = {"sub": str(host_id), "game_id": game_id}

        with patch("app.game.endpoints.jwt.decode", return_value=valid_payload):

            response = client.post(
                GAME_START_URL,
                headers={"Authorization": f"Bearer {host_token}"},
            )

            # ASSERTIONS
            assert response.status_code == 409
            assert (
                "already" in response.json()["detail"]
                or "progress" in response.json()["detail"]
            )

            updated_game = (
                db_session.query(Game).filter(Game.id == game_id).first()
            )
            assert updated_game.status == "IN_PROGRESS"

    def test_game_not_found(self, client: TestClient, db_session: Session):
        """
        Verifies that the endpoint returns 404 Not Found when the game ID
        encoded in the token does not exist in the database.
        """
        fake_game_id = 9999
        fake_player_id = 1
        fake_token = jose_jwt.encode(
            {"sub": str(fake_player_id), "game_id": fake_game_id},
            SECRET_KEY,
            algorithm=ALGORITHM,
        )

        valid_payload = {"sub": str(fake_player_id), "game_id": fake_game_id}

        with patch("app.game.endpoints.jwt.decode", return_value=valid_payload):
            # Act
            response = client.post(
                GAME_START_URL,
                headers={"Authorization": f"Bearer {fake_token}"},
            )

            # Assertions
            assert response.status_code == 404
            assert "Game not found" in response.json()["detail"]

    def test_player_not_in_game(
        self, client: TestClient, db_session: Session, game_in_db: Game
    ):
        """
        Verifies that the endpoint returns 404 Not Found when the player ID
        encoded in the token does not belong to the specified game.
        """
        game_id = game_in_db.id
        fake_player_id = 9999
        fake_token = jose_jwt.encode(
            {"sub": str(fake_player_id), "game_id": game_id},
            SECRET_KEY,
            algorithm=ALGORITHM,
        )

        valid_payload = {"sub": str(fake_player_id), "game_id": game_id}

        with patch("app.game.endpoints.jwt.decode", return_value=valid_payload):
            response = client.post(
                GAME_START_URL,
                headers={"Authorization": f"Bearer {fake_token}"},
            )

            assert response.status_code == 404
            assert "Player not found in this game" in response.json()["detail"]

    def test_create_deck_endpoint_creates_and_distribute_card(
        self, client: TestClient, db_session
    ):
        """
        Verifies the card creation and distribution process upon game start.
        It checks the total number of cards created, the number of cards in
        each player's HAND (6), the presence of the 'Not so fast...' card,
        the remaining DECK size, and the number of DRAFT cards (3).
        """
        response_game = client.post(
            "/games/", json={"name": "Card Test Game", "max_players": 4}
        )
        assert response_game.status_code == 201
        game_in_db = (
            db_session.query(Game).filter(Game.name == "Card Test Game").first()
        )
        assert game_in_db is not None

        players = []
        for i in range(3):
            response = client.post(
                "/player/",
                json={
                    "name": f"Player{i+1}",
                    "avatar_id": i,
                    "birthday": "2000-01-01",
                },
                params={"game_id": game_in_db.id},
            )
            assert response.status_code == 201
            data = response.json()
            players.append(data["player"][i])

        host_id = players[0]["id"]
        game_id = game_in_db.id

        host_token = jose_jwt.encode(
            {"sub": str(host_id), "game_id": game_id},
            SECRET_KEY,
            algorithm=ALGORITHM,
        )

        valid_payload = {"sub": str(host_id), "game_id": game_id}

        # ---  Mock WS ---
        with (
            patch("app.game.endpoints.jwt.decode", return_value=valid_payload),
            patch(
                "app.websocket.manager.websocket_manager.notify_game_start"
            ) as mock_notify,
        ):

            response = client.post(
                GAME_START_URL,
                headers={"Authorization": f"Bearer {host_token}"},
            )
            assert response.status_code == 200
            assert response.json()["message"] == "Game started successfully"

        cards = db_session.query(Card).filter(Card.game_id == game_id).all()
        assert len(cards) == FULL_DECK_SIZE + len(players) * 3

        for player in game_in_db.player:
            hand_cards = [
                c
                for c in cards
                if c.player_id == player.id and c.ubication == "HAND"
            ]

            assert len(hand_cards) == CARDS_PER_PLAYER
            assert any(c.name == "Not so fast..." for c in hand_cards)

        deck_cards = [c for c in cards if c.ubication == "DECK"]
        draft_cards = [c for c in cards if c.ubication == "DRAFT"]

        expected_deck_count = (
            FULL_DECK_SIZE - CARDS_PER_PLAYER * len(players) - len(draft_cards)
        )

        assert len(deck_cards) == expected_deck_count
        assert len(draft_cards) == 3
        assert all(c.game_id == game_id for c in cards)


def test_get_card_draft_returns_correct_format(
    client: TestClient, db_session: Session, game_in_db: Game
):
    """
    Verifies that the /games/card-draft endpoint returns the list of cards
    in the DRAFT location in the expected format (list of dicts with 'id' and 'name').
    """

    response_player = client.post(
        "/player/",
        json={"name": "HostPlayer", "avatar_id": 1, "birthday": "2000-01-01"},
        params={"game_id": game_in_db.id},
    )
    player_data = response_player.json()
    host_id = player_data["player"][0]["id"]
    host_token = player_data["token"]

    from app.card.models import Card

    for i in range(3):
        draft_card = Card(
            name=f"DraftCard{i+1}",
            type="REGULAR",
            game_id=game_in_db.id,
            ubication="DRAFT",
            is_visible=True,
        )
        db_session.add(draft_card)

    db_session.commit()

    response = client.get(
        "/games/card-draft", headers={"Authorization": f"Bearer {host_token}"}
    )
    assert response.status_code == 200

    data = response.json()
    assert "card_draft" in data
    assert len(data["card_draft"]) == 3
    assert all("id" in c and "name" in c for c in data["card_draft"])


CARD_DRAFT_URL = "/games/card-draft"


def test_get_card_draft_invalid_token(client):
    """
    Verifies that the /games/card-draft endpoint returns 401 Unauthorized
    when the JWT cannot be decoded.
    """
    with patch("app.game.endpoints.jwt.decode", side_effect=JWTError):
        res = client.get(
            CARD_DRAFT_URL, headers={"Authorization": "Bearer badtoken"}
        )
        assert res.status_code == 401
        assert res.json()["detail"] == "Invalid token"


def test_get_card_draft_service_exception(client):
    """
    Verifies internal server error handling (500) when the CardService fails
    to retrieve the draft cards due to an internal exception.
    """
    fake_payload = {"game_id": 1}
    with (
        patch("app.game.endpoints.jwt.decode", return_value=fake_payload),
        patch(
            "app.game.endpoints.CardService.get_draft_cards",
            side_effect=Exception("DB down"),
        ),
    ):
        res = client.get(
            CARD_DRAFT_URL, headers={"Authorization": "Bearer faketoken"}
        )
        assert res.status_code == 500
        assert "Error retrieving draft cards" in res.json()["detail"]
