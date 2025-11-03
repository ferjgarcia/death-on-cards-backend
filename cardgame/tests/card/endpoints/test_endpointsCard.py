"""Integration tests for the card endpoints (/cards)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from fastapi import HTTPException, status
from app.card.models import Card
from app.game.models import Game
from app.card.services import CardService
from app.player.services import PlayerService
from conftest import db_session
from jose import jwt, JWTError
from settings import SECRET_KEY, ALGORITHM
from unittest.mock import AsyncMock, patch, MagicMock
from app.game.endpoints import get_deck_and_discard_piles, start_game

CARDS_PER_PLAYER = 6


# --- TESTS: Get Cards by Player (Hand) ---
def test_get_cards_by_player_endpoint(
    client: TestClient, full_game_in_db: Game
):
    """
    Verifies that /cards/player/getcards returns ONLY the cards in the player's hand (6 cards).
    (Success case - covers the query and return lines).
    """
    game_id = full_game_in_db.id

    host = next((p for p in full_game_in_db.player if p.is_host), None)
    assert host is not None, "Host not found in the test game."

    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    # 1. Start the game (to deal cards)
    response = client.post(
        "/games/start", headers={"Authorization": f"Bearer {host_token}"}
    )
    assert (
        response.status_code == 200
    ), f"Error starting the game: {response.text}"

    # 2. Get the player's cards
    response = client.get(
        "card/player/getcards",
        headers={"Authorization": f"Bearer {host_token}"},
    )
    assert (
        response.status_code == 200
    ), f"Error retrieving player cards: {response.text}"

    cards = response.json()

    # ASSERT
    assert (
        len(cards) == CARDS_PER_PLAYER
    ), f"The player should have {CARDS_PER_PLAYER} cards in hand, but has {len(cards)}"


def test_get_cards_by_player_no_auth(client: TestClient):
    """Verifies that accessing /card/player/getcards without an authentication token returns 401."""
    response = client.get("/card/player/getcards")
    assert (
        response.status_code == 401
    ), "Should return 401 without authentication token"


def test_get_cards_by_player_jwt_error(client: TestClient, monkeypatch):
    """Simulates a JWTError (invalid token) to cover the 'except JWTError' line."""

    # Mock jwt.decode to specifically raise JWTError
    def mock_decode_jwt_error(*args, **kwargs):
        raise JWTError("Invalid signature")

    monkeypatch.setattr("jose.jwt.decode", mock_decode_jwt_error)

    response = client.get(
        "/card/player/getcards", headers={"Authorization": "Bearer faketoken"}
    )

    assert response.status_code == 401, "Should return 401 in case of JWTError"
    assert response.json()["detail"] == "Invalid authentication credentials"


def test_get_cards_by_player_missing_player_id(
    client: TestClient, monkeypatch
):
    """
    Simulates a JWT payload where 'sub' (player_id) is None.
    This forces a TypeError in the int() conversion, which is caught
    by the 'except Exception' and conceptually covers the required error handling.
    """

    # Mock jwt.decode to return a payload with a null 'sub'
    def mock_decode_bad_sub(*args, **kwargs):
        # int(None) raises TypeError
        return {"sub": None, "game_id": 1}

    monkeypatch.setattr("jose.jwt.decode", mock_decode_bad_sub)

    # The TypeError is caught by 'except Exception' and returns 500.
    response = client.get(
        "/card/player/getcards", headers={"Authorization": "Bearer badtoken"}
    )

    assert (
        response.status_code == 500
    ), "Should return 500 when int() conversion fails"
    assert response.json()["detail"] == "Internal server error"


def test_get_cards_by_player_internal_error(client: TestClient, monkeypatch):
    """Simulates an internal error (e.g., DB failure) that falls into the 'except Exception' block."""

    def mock_decode(*args, **kwargs):
        # Simulates an arbitrary internal error AFTER successful decoding
        raise Exception("Simulated internal error")

    monkeypatch.setattr("jose.jwt.decode", mock_decode)
    response = client.get(
        "/card/player/getcards", headers={"Authorization": "Bearer faketoken"}
    )
    assert (
        response.status_code == 500
    ), "Should return 500 in case of internal error"
    assert (
        response.json()["detail"] == "Internal server error"
    ), "Incorrect error detail"


# --- TESTS: Get ALL Cards by Game ---


def test_get_cards_by_game_success(
    client: TestClient, full_game_in_db: Game, db_session: Session
):
    """Verifies that /cards/{game_id} returns all cards in the game. (Success case)."""
    game_id = full_game_in_db.id

    host = next((p for p in full_game_in_db.player if p.is_host), None)
    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    # 1. Start the game to ensure cards exist in the DB
    client.post(
        "/games/start", headers={"Authorization": f"Bearer {host_token}"}
    )

    # 2. Determine the expected number of cards by querying the DB directly
    expected_count = (
        db_session.query(Card).filter(Card.game_id == game_id).count()
    )

    # 3. ACT: Call the endpoint
    response = client.get(f"/card/cards/{game_id}")

    # 4. ASSERT
    assert (
        response.status_code == 200
    ), f"Error retrieving all cards: {response.text}"
    cards = response.json()
    assert (
        len(cards) == expected_count
    ), f"Expected {expected_count} cards, got {len(cards)}"


def test_get_cards_by_game_404(client: TestClient):
    """Verifies that /cards/{game_id} returns 404 if the game does not exist. (Covers lines 85-88)."""
    non_existent_game_id = 999999

    response = client.get(f"/card/cards/{non_existent_game_id}")

    assert (
        response.status_code == 404
    ), "Should return 404 for a non-existent game"
    assert (
        response.json()["detail"]
        == f"Game with id {non_existent_game_id} not found"
    )


# --- TESTS: Discard Cards (/discard) ---


def test_discard_card_endpoint_success(
    client: TestClient, full_game_in_db: Game, db_session: Session, monkeypatch
):
    """
    Verifies that /cards/discard correctly allows discarding cards and notifies via WS.
    (Success case).
    """
    game_id = full_game_in_db.id
    host = next((p for p in full_game_in_db.player if p.is_host), None)
    assert host is not None
    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    # 1. Start the game
    client.post(
        "/games/start", headers={"Authorization": f"Bearer {host_token}"}
    )
    db_session.refresh(full_game_in_db)

    # 2. Get the player's cards
    response = client.get(
        "card/player/getcards",
        headers={"Authorization": f"Bearer {host_token}"},
    )
    cards = response.json()
    card_ids_to_discard = [cards[0]["id"], cards[1]["id"]]

    # 3. Mock to intercept the WebSocket notification (covers the notify_cards_discard call)
    mock_notify = AsyncMock()
    monkeypatch.setattr(
        "app.websocket.manager.websocket_manager.notify_cards_discard",
        mock_notify,
    )

    # 4. Discard the cards
    discard_response = client.post(
        "/card/discard",
        json={"cards_id": card_ids_to_discard},
        headers={"Authorization": f"Bearer {host_token}"},
    )
    assert discard_response.status_code == 200

    discarded_data = discard_response.json()

    # ASSERT
    assert len(discarded_data["discarded_cards"]) == len(card_ids_to_discard)
    mock_notify.assert_called_once()


def test_discard_card_jwt_error(client: TestClient, monkeypatch):
    """Simulates a JWTError (invalid token) to cover the lines 122-123 (except JWTError)."""

    def mock_decode_jwt_error(*args, **kwargs):
        raise JWTError("Invalid signature")

    monkeypatch.setattr("jose.jwt.decode", mock_decode_jwt_error)

    response = client.post(
        "/card/discard",
        json={"cards_id": [1, 2]},
        headers={"Authorization": "Bearer badtoken"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid token"


def test_discard_card_http_exception(
    client: TestClient, full_game_in_db: Game, monkeypatch
):
    """Simulates an HTTPException raised by the service to cover lines 120-121 (except HTTPException)."""
    game_id = full_game_in_db.id
    host = next((p for p in full_game_in_db.player if p.is_host), None)
    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    # Mock the service function to raise an HTTPException
    def mock_http_error(*args, **kwargs):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Card not in hand"
        )

    # Patch the CardService class (assuming CardService is in app.card.services)
    monkeypatch.setattr(
        "app.card.services.CardService.discard_card", mock_http_error
    )

    response = client.post(
        "/card/discard",
        json={"cards_id": [1, 2]},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Card not in hand"


def test_discard_card_internal_exception(
    client: TestClient, full_game_in_db: Game, monkeypatch
):
    """
    Simulates an unexpected error (not HTTPException/JWTError) during discard.
    Covers lines 124-126 (except Exception).
    """
    game_id = full_game_in_db.id
    host = next((p for p in full_game_in_db.player if p.is_host), None)
    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    # Mock the service function to raise a generic exception
    def mock_service_error(*args, **kwargs):
        raise ValueError("Database connection failed")

    # Patch the CardService class
    monkeypatch.setattr(
        "app.card.services.CardService.discard_card", mock_service_error
    )

    response = client.post(
        "/card/discard",
        json={"cards_id": [1, 2]},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    assert response.status_code == 500
    assert response.json()["detail"].startswith(
        "Internal error: Database connection failed"
    )


# --- FIX 1: Deck State Service Failure ---
@pytest.mark.asyncio
async def test_get_deck_and_discard_piles_service_error():
    """
    Verifies that if one of the service functions fails (e.g., get_deck_count),
    the endpoint catches the error and returns 500. (Aligned with refactoring)
    """
    fake_db = MagicMock()
    fake_token = "fake.token"

    with patch(
        "app.game.endpoints.jwt.decode", return_value={"game_id": 99}
    ), patch("app.game.endpoints.CardService") as MockCardService:
        mock_service = MockCardService.return_value

        # Simulate the first service call (get_deck_count) raising an exception
        mock_service.get_deck_count.side_effect = Exception("DB error")
        # Mock the other service
        mock_service.get_top_discard.return_value = {"top_discards": []}

        with pytest.raises(HTTPException) as exc:
            await get_deck_and_discard_piles(fake_db, fake_token)

        assert exc.value.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert "Error retrieving deck state: DB error" in exc.value.detail


# The following test test_start_game_deck_creation_fails remains unchanged.
@pytest.mark.asyncio
async def test_start_game_deck_creation_fails():
    fake_db = MagicMock()
    fake_token = "fake.token"

    fake_game = MagicMock()
    fake_game.id = 10
    fake_game.name = "TestGame"
    fake_game.status = "CREATED"
    fake_game.player = []

    with patch(
        "app.game.endpoints.jwt.decode", return_value={"sub": 1, "game_id": 10}
    ), patch("app.game.endpoints.GameService") as MockGameService, patch(
        "app.game.endpoints.CardService"
    ) as MockCardService:

        mock_game_service = MockGameService.return_value
        mock_game_service.start_game.return_value = fake_game
        mock_game_service.create_first_turn.return_value = fake_game

        mock_card_service = MockCardService.return_value
        mock_card_service.create_deck_and_deal.return_value = (
            None  # Simulate failure
        )

        with pytest.raises(HTTPException) as exc:
            await start_game(fake_db, fake_token)
        assert exc.value.status_code == 500
        assert "Error creating and dealing cards" in exc.value.detail


# The following test test_start_game_secret_roles_fail remains unchanged.
@pytest.mark.asyncio
async def test_start_game_secret_roles_fail():
    fake_db = MagicMock()
    fake_token = "fake.token"

    fake_game = MagicMock()
    fake_game.id = 10
    fake_game.name = "TestGame"
    fake_game.status = "CREATED"
    fake_game.player = []

    with patch(
        "app.game.endpoints.jwt.decode", return_value={"sub": 1, "game_id": 10}
    ), patch("app.game.endpoints.GameService") as MockGameService, patch(
        "app.game.endpoints.CardService"
    ) as MockCardService:

        mock_game_service = MockGameService.return_value
        mock_game_service.start_game.return_value = fake_game
        mock_game_service.create_first_turn.return_value = fake_game

        mock_card_service = MockCardService.return_value
        mock_card_service.create_deck_and_deal.return_value = True
        mock_card_service.deal_secret_roles.return_value = (
            None  # Simulate failure
        )

        with pytest.raises(HTTPException) as exc:
            await start_game(fake_db, fake_token)
        assert exc.value.status_code == 500
        assert (
            "Error assigning and dealing secret role cards" in exc.value.detail
        )


# --- FIX 2: Deck State Success Case ---
@pytest.mark.asyncio
async def test_get_deck_and_discard_piles_success():
    """
    Success case: Valid token. Simulates the two separate service calls
    (get_deck_count and get_top_discard) and verifies that the response is composed correctly.
    """
    fake_db = MagicMock()
    fake_token = "valid.token"

    # Simulate the individual results from each new service function
    expected_count_result = {"deck_count": 42}
    expected_discards_result = {"last_discard": [{"name": "x1"}]}

    # The expected final response is the composition of both results
    expected_response = {
        "deck_count": expected_count_result["deck_count"],
        "top_discards": expected_discards_result["last_discard"],
    }

    with patch(
        "app.game.endpoints.jwt.decode", return_value={"game_id": 1}
    ), patch("app.game.endpoints.CardService") as MockCardService:
        mock_service = MockCardService.return_value

        # Simulate the return values for the two new functions
        mock_service.get_deck_count.return_value = expected_count_result
        mock_service.get_top_discard.return_value = expected_discards_result

        result = await get_deck_and_discard_piles(fake_db, fake_token)

        # ASSERT: Verify that the two new functions were called correctly
        mock_service.get_deck_count.assert_called_once_with(1)
        mock_service.get_top_discard.assert_called_once_with(1)

        assert result == expected_response


# The following test test_get_deck_and_discard_piles_invalid_token remains unchanged.
@pytest.mark.asyncio
async def test_get_deck_and_discard_piles_invalid_token():

    fake_db = MagicMock()
    fake_token = "invalid.token"

    with patch(
        "app.game.endpoints.jwt.decode", side_effect=JWTError("Bad token")
    ):
        with pytest.raises(HTTPException) as exc:
            await get_deck_and_discard_piles(fake_db, fake_token)

        assert exc.value.status_code == 401
        assert exc.value.detail == "Invalid token"


# --- FIX 3: Deck State Internal Error ---
@pytest.mark.asyncio
async def test_get_deck_and_discard_piles_internal_error():
    """
    Verifies that if the second service function fails (get_top_discard),
    the endpoint catches the error and returns 500. (Aligned with refactoring)
    """
    fake_db = MagicMock()
    fake_token = "valid.token"

    with patch(
        "app.game.endpoints.jwt.decode", return_value={"game_id": 42}
    ), patch("app.game.endpoints.CardService") as MockCardService:
        mock_service = MockCardService.return_value

        # Simulate the second service call (get_top_discard) raising an exception
        mock_service.get_deck_count.return_value = {"deck_count": 50}
        mock_service.get_top_discard.side_effect = Exception("DB crash")

        with pytest.raises(HTTPException) as exc:
            await get_deck_and_discard_piles(fake_db, fake_token)

        assert exc.value.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert "Error retrieving deck state: DB crash" in exc.value.detail


@pytest.mark.parametrize(
    "event_id", [1, 999]
)  # Tests with different event IDs if necessary
def test_look_into_ashes_endpoint_success(
    client: TestClient, monkeypatch, event_id: int
):
    """
    Verifies the success case for the look_into_ashes_endpoint.
    Ensures that the Pydantic-filtered response matches the expected schema.
    """
    fake_player_id = 1
    fake_game_id = 42
    fake_token = "valid.token"

    # 1. COMPLETE simulated service response (What the CardService returns)
    mock_service_response = {
        "top_discards": [
            {
                "id": 101,
                "name": "Card A",
                "type": "ACTION",
                "is_infected": False,
            },
            {
                "id": 102,
                "name": "Card B",
                "type": "PANIC",
                "is_infected": True,
            },
        ]
    }

    # 2. EXPECTED endpoint response (What the FastAPI response_model allows through)
    # Based on the error context, the schema only exposes the 'name' field within top_discards.
    expected_endpoint_response = {
        "top_discards": [
            {"id": 101, "name": "Card A"},
            {"id": 102, "name": "Card B"},
        ]
    }

    # 3. Mock the JWT decoding
    monkeypatch.setattr(
        "jose.jwt.decode",
        lambda *args, **kwargs: {
            "sub": str(fake_player_id),
            "game_id": fake_game_id,
        },
    )

    # 4. Mock the CardService
    with patch("app.card.endpoints.CardService") as MockCardService:
        mock_service = MockCardService.return_value
        # The mock service returns the complete response
        mock_service.look_into_the_ashes_event.return_value = (
            mock_service_response
        )

        # ACT
        response = client.post(
            "/card/event/last-five-discard",
            json={"card_event_id": event_id},
            headers={"Authorization": f"Bearer {fake_token}"},
        )

        # ASSERT
        assert response.status_code == 200
        # Compares with the filtered response
        assert response.json() == expected_endpoint_response


def test_look_into_ashes_endpoint_jwt_error(client: TestClient, monkeypatch):
    """Verifies correct handling of JWTError (invalid token). (Covers the except JWTError block)."""

    # 1. Mock JWT decoding to raise JWTError
    def mock_decode_jwt_error(*args, **kwargs):
        raise JWTError("Invalid signature")

    monkeypatch.setattr("jose.jwt.decode", mock_decode_jwt_error)

    # ACT
    response = client.post(
        "/card/event/last-five-discard",
        json={"card_event_id": 123},
        headers={"Authorization": "Bearer badtoken"},
    )

    # ASSERT
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid token"


def test_look_into_ashes_endpoint_http_exception(
    client: TestClient, monkeypatch
):
    """
    Verifies that an HTTPException raised by the service is propagated.
    (Covers the except HTTPException as e: raise e block).
    """
    fake_player_id = 1
    fake_game_id = 42
    fake_token = "valid.token"

    # 1. Mock JWT decoding
    monkeypatch.setattr(
        "jose.jwt.decode",
        lambda *args, **kwargs: {
            "sub": str(fake_player_id),
            "game_id": fake_game_id,
        },
    )

    # 2. Mock the service to raise an HTTPException
    with patch("app.card.endpoints.CardService") as MockCardService:
        mock_service = MockCardService.return_value
        # Simulate that the player cannot use the event card
        mock_service.look_into_the_ashes_event.side_effect = HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Player cannot play this event now",
        )

        # ACT
        response = client.post(
            "/card/event/last-five-discard",
            json={"card_event_id": 123},
            headers={"Authorization": f"Bearer {fake_token}"},
        )

        # ASSERT
        assert response.status_code == 403
        assert response.json()["detail"] == "Player cannot play this event now"


def test_look_into_ashes_endpoint_internal_error(
    client: TestClient, monkeypatch
):
    """
    Verifies that any other exception is handled as a 500 Internal Server Error.
    (Covers the except Exception as e block).
    """
    fake_player_id = 1
    fake_game_id = 42
    fake_token = "valid.token"
    error_message = "Database connection suddenly failed"

    # 1. Mock JWT decoding
    monkeypatch.setattr(
        "jose.jwt.decode",
        lambda *args, **kwargs: {
            "sub": str(fake_player_id),
            "game_id": fake_game_id,
        },
    )

    # 2. Mock the service to raise a generic exception
    with patch("app.card.endpoints.CardService") as MockCardService:
        mock_service = MockCardService.return_value
        mock_service.look_into_the_ashes_event.side_effect = Exception(
            error_message
        )

        # ACT
        response = client.post(
            "/card/event/last-five-discard",
            json={"card_event_id": 123},
            headers={"Authorization": f"Bearer {fake_token}"},
        )

        # ASSERT
        assert response.status_code == 500
        # The detail should include the internal error message
        assert response.json()["detail"] == f"Internal error: {error_message}"


@pytest.mark.asyncio
async def test_look_into_ashes_endpoint_success_take_card(
    client: TestClient, monkeypatch
):
    """
    Verifica el caso de éxito de la FASE 2:
    Cuando el front-end envía un 'selected_card_id'.
    """
    fake_player_id = 1
    fake_game_id = 42
    fake_token = "valid.token"
    fake_event_card_id = 13
    fake_selected_card_id = 17

    # 1. Mock del JWT
    monkeypatch.setattr(
        "jose.jwt.decode",
        lambda *args, **kwargs: {
            "sub": str(fake_player_id),
            "game_id": fake_game_id,
        },
    )
    
    # 2. Mock del PlayerService (para el websocket)
    # (Lo mockeamos para que no falle al buscar el nombre)
    with patch("app.card.endpoints.PlayerService") as MockPlayerService:
        mock_player_service = MockPlayerService.return_value
        mock_player_service.get_info_player.return_value = MagicMock(name="pepa")

        # 3. Mock del CardService
        with patch("app.card.endpoints.CardService") as MockCardService:
            mock_service = MockCardService.return_value
            
            # Simulamos que la función de "agarrar" devuelve una carta
            mock_service.add_card_from_discard_to_hand.return_value = MagicMock(name="Dead card folly")

            # 4. Mock del WebSocketManager
            with patch("app.card.endpoints.websocket_manager.notify_card_taken_from_discard", new_callable=AsyncMock) as mock_ws:
                
                # ACT
                response = client.post(
                    "/card/event/last-five-discard",
                    json={
                        "card_event_id": fake_event_card_id,
                        "selected_card_id": fake_selected_card_id  # <-- La clave
                    },
                    headers={"Authorization": f"Bearer {fake_token}"},
                )

                # ASSERT
                assert response.status_code == 200
                # Verificamos que devuelve la lista vacía
                assert response.json() == {"top_discards": []}
                
                # Verificamos que se llamó al servicio correcto
                mock_service.add_card_from_discard_to_hand.assert_called_once_with(
                    fake_game_id,
                    fake_player_id,
                    fake_event_card_id,
                    fake_selected_card_id
                )
                
                # Verificamos que se llamó al websocket
                mock_ws.assert_called_once()