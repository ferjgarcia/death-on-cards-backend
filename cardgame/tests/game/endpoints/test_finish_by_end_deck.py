import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from app.game.services import GameService
from app.game.models import Game
from app.card.models import Card
from app.player.models import Player
from main import app
from fastapi.testclient import TestClient
from fastapi import HTTPException
from app.game.endpoints import end_turn


# -----------------------------
# Helper: Create valid JWT token
# -----------------------------
def create_token(player_id: int, game_id: int):
    """
    Creates a JWT token for player authentication in a game request.
    """
    payload = {"sub": str(player_id), "game_id": game_id}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


@pytest.mark.asyncio
async def test_check_and_finish_game_not_finished(mocker, db_session):
    """
    Verifies the game status remains 'IN_PROGRESS' when the deck is not empty
    and the last card is not the "Murderer escapes!" event.
    """

    game = Game(id=1, name="Finish test", status="IN_PROGRESS", max_players=2)
    db_session.add(game)
    db_session.commit()

    # Crear cartas regulares
    cards = [
        Card(
            id=1,
            type="EVENT",
            name="Detective",
            ubication="DECK",
            is_visible=False,
            game_id=game.id,
        ),
        Card(
            id=2,
            type="EVENT",
            name="Murderer escapes!",
            ubication="DECK",
            is_visible=False,
            game_id=game.id,
        ),
    ]
    db_session.add_all(cards)
    db_session.commit()

    service = GameService(db_session)

    # Mockear el broadcast
    mocker.patch("app.game.services.websocket_manager", new=AsyncMock())

    result = await service.check_and_finish_game(game)

    assert result is False
    assert game.status == "IN_PROGRESS"


@pytest.mark.asyncio
async def test_check_and_finish_game_last_card_not_murderer(mocker, db_session):
    """
    Verifies the game status remains 'IN_PROGRESS' when the deck has only one card
    and that card is NOT the "Murderer escapes!" event.
    """

    game = Game(id=2, name="Finish test", status="IN_PROGRESS", max_players=2)
    db_session.add(game)
    db_session.commit()

    db_session.add(
        Card(
            type="EVENT",
            name="Detective",
            ubication="DECK",
            is_visible=False,
            game_id=game.id,
        )
    )
    db_session.commit()

    service = GameService(db_session)
    mocker.patch("app.game.services.websocket_manager", new=AsyncMock())

    result = await service.check_and_finish_game(game)

    assert result is False
    assert game.status == "IN_PROGRESS"


@pytest.mark.asyncio
async def test_check_and_finish_game_success(mocker, db_session):
    """
    Verifies that the game status changes to 'FINISHED' and a broadcast notification
    is sent when the last card remaining in the deck is the "Murderer escapes!" event.
    """
    game = Game(id=3, name="Finish test", status="IN_PROGRESS", max_players=2)
    db_session.add(game)
    db_session.commit()

    db_session.add(
        Card(
            type="EVENT",
            name="Murderer escapes!",
            ubication="DECK",
            is_visible=False,
            game_id=game.id,
        )
    )
    db_session.commit()

    # 👇 FIX: patch correcto
    mock_ws = AsyncMock()
    mocker.patch("app.websocket.manager.websocket_manager", mock_ws)

    service = GameService(db_session)
    result = await service.check_and_finish_game(game)

    assert result is True
    assert game.status == "FINISHED"

    mock_ws.broadcast_to_game.assert_awaited_once_with(
        {
            "type": "notify",
            "description": "game_finished",
            "game_id": game.id,
            "status": "FINISHED",
            "winner": "MURDERER",
        },
        game.id,
    )


@pytest.mark.asyncio
async def test_end_turn_game_finished():
    """
    Tests the `end_turn` endpoint's flow when the turn service confirms the game
    has finished immediately after the turn ends. Verifies the correct
    "Game finished" message and broadcast are triggered.
    """
    mock_db = MagicMock()
    mock_token = "fake_token"

    with (
        patch("app.game.endpoints.jwt.decode") as mock_jwt_decode,
        patch("app.game.endpoints.GameService") as MockGameService,
        patch(
            "app.websocket.manager.websocket_manager", new_callable=AsyncMock
        ) as mock_ws_manager,
    ):

        mock_jwt_decode.return_value = {"sub": 1, "game_id": 100}

        service_instance = MockGameService.return_value
        next_player_mock = MagicMock()
        next_player_mock.id = 2
        service_instance.end_turn.return_value = next_player_mock
        service_instance.get_info_game.return_value = MagicMock(id=100)
        service_instance.check_and_finish_game = AsyncMock(return_value=True)

        # Ahora broadcast_to_game es awaitable
        mock_ws_manager.broadcast_to_game = AsyncMock()

        response = await end_turn(db=mock_db, token=mock_token)

        assert response["message"] == "Game finished. Winner: Murderer"
        assert response["game_id"] == 100

        service_instance.end_turn.assert_called_once_with(100, 1)
        service_instance.check_and_finish_game.assert_awaited_once()
        mock_ws_manager.broadcast_to_game.assert_awaited()
