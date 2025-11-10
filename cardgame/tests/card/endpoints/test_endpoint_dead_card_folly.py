import pytest
from unittest.mock import AsyncMock, MagicMock
from jose import jwt
from app.card.models import Card
from app.game.models import Game
from sqlalchemy.orm import Session
from fastapi.testclient import TestClient
from settings import SECRET_KEY, ALGORITHM

CARD_NAME_FOLLY = "Dead card folly"


def setup_folly_test(client: TestClient, db_session: Session, full_game_in_db: Game):
    """Helper para preparar la BD para los tests de Dead Card Folly.

    1. Inicia la partida.
    2. Le da la carta Dead card folly al Host (P1).
    3. Pone el turno en el Host.
    4. Devuelve host, token y la carta de evento.
    """
    game_id = full_game_in_db.id
    host = next(p for p in full_game_in_db.player if p.is_host)
    host_token = jwt.encode({"sub": str(host.id), "game_id": game_id}, SECRET_KEY, algorithm=ALGORITHM)

    start_response = client.post("/games/start", headers={"Authorization": f"Bearer {host_token}"})
    assert start_response.status_code == 200, "El setup falló: no se pudo iniciar la partida"

    db_session.refresh(host)

    event_card = db_session.query(Card).filter(Card.player_id == host.id, Card.name == CARD_NAME_FOLLY).first()

    if not event_card:
        card_in_hand = host.cards[0]

        card_event_to_swap = db_session.query(Card).filter(Card.game_id == game_id, Card.name == CARD_NAME_FOLLY).first()
        assert card_event_to_swap is not None, f"No se encontró la carta '{CARD_NAME_FOLLY}' en el juego"

        old_ub = card_event_to_swap.ubication
        old_pid = card_event_to_swap.player_id
        old_do = card_event_to_swap.deck_order

        card_in_hand.ubication = old_ub
        card_in_hand.player_id = old_pid
        card_in_hand.deck_order = old_do

        card_event_to_swap.ubication = "HAND"
        card_event_to_swap.player_id = host.id
        card_event_to_swap.deck_order = None

        db_session.add_all([card_in_hand, card_event_to_swap])
        event_card = card_event_to_swap

    full_game_in_db.current_turn = host.id
    db_session.commit()

    return host, host_token, event_card


@pytest.mark.asyncio
async def test_play_dead_card_folly_success(client: TestClient, full_game_in_db: Game, db_session: Session, monkeypatch):
    """Prueba el caso de éxito: Se consume la carta y se notifica por WS."""
    host, host_token, event_card = setup_folly_test(client, db_session, full_game_in_db)
    game_id = full_game_in_db.id

    mock_ws = AsyncMock()
    monkeypatch.setattr("app.websocket.manager.websocket_manager.notify_dead_card_folly_started", mock_ws)

    mock_player = MagicMock()
    mock_player.name = host.name
    monkeypatch.setattr("app.player.services.PlayerService.get_info_player", lambda s, p_id: mock_player)

    response = client.post(
        "/card/event/dead-card-folly",
        json={"card_event_id": event_card.id, "way": "left"},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    assert response.status_code == 204

    db_session.refresh(event_card)
    assert event_card.ubication == "DISCARD"
    assert event_card.is_visible is True

    mock_ws.assert_called_once_with(game_id, host.id, host.name, "left")


@pytest.mark.asyncio
async def test_play_dead_card_folly_fail_not_your_turn(client: TestClient, full_game_in_db: Game, db_session: Session):
    """Prueba el fallo si no es el turno del jugador."""
    host, host_token, event_card = setup_folly_test(client, db_session, full_game_in_db)

    other_player = next(p for p in full_game_in_db.player if not p.is_host)
    full_game_in_db.current_turn = other_player.id
    db_session.commit()

    response = client.post(
        "/card/event/dead-card-folly",
        json={"card_event_id": event_card.id, "way": "right"},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Not your turn"


@pytest.mark.asyncio
async def test_play_dead_card_folly_fail_invalid_card_name(client: TestClient, full_game_in_db: Game, db_session: Session):
    """Prueba el fallo si se usa una carta que no es 'Dead card folly'."""
    host, host_token, _ = setup_folly_test(client, db_session, full_game_in_db)

    card_in_hand = db_session.query(Card).filter(Card.player_id == host.id, Card.name != CARD_NAME_FOLLY).first()
    assert card_in_hand is not None

    response = client.post(
        "/card/event/dead-card-folly",
        json={"card_event_id": card_in_hand.id, "way": "left"},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid event card"


@pytest.mark.asyncio
async def test_play_dead_card_folly_fail_invalid_way(client: TestClient, full_game_in_db: Game, db_session: Session):
    """Prueba el fallo si el parámetro 'way' es incorrecto."""
    host, host_token, event_card = setup_folly_test(client, db_session, full_game_in_db)

    response = client.post(
        "/card/event/dead-card-folly",
        json={"card_event_id": event_card.id, "way": "diagonal"},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    assert response.status_code == 400
    assert "Invalid 'way' parameter" in response.json()["detail"]