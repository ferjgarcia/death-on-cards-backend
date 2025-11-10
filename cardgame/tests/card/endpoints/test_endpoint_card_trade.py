"""Tests for the card trade endpoint"""
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from jose import jwt
from app.card.models import Card
from app.game.models import Game
from app.player.models import Player
from app.card.dtos import CardType
from sqlalchemy.orm import Session
from fastapi.testclient import TestClient
from settings import SECRET_KEY, ALGORITHM

CARD_NAME_TRADE = "Card trade"

def setup_card_trade_test(
    client: TestClient, db_session: Session, full_game_in_db: Game
):
    """
    Helper para preparar la BD para los tests de "Card Trade":
    1. Inicia la partida.
    2. Le da la carta "Card trade" al Host (P1).
    3. Pone el turno en el Host.
    4. Devuelve host, token, otro jugador y la carta de evento.
    """
    game_id = full_game_in_db.id
    host = next(p for p in full_game_in_db.player if p.is_host)
    other_player = next(p for p in full_game_in_db.player if not p.is_host)
    
    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    # 1. Iniciar la partida
    start_response = client.post(
        "/games/start",
        headers={"Authorization": f"Bearer {host_token}"}
    )
    assert start_response.status_code == 200, "El setup falló: no se pudo iniciar la partida"
    
    db_session.refresh(host) 

    # 2. Darle la carta de evento al host
    
    # Ver si ya la tiene
    event_card = db_session.query(Card).filter(
        Card.player_id == host.id,
        Card.name == CARD_NAME_TRADE
    ).first()
    
    if not event_card:
        # No la tiene, hacer intercambio
        card_in_hand = host.cards[0]
        
        card_event_to_swap = db_session.query(Card).filter(
            Card.game_id == game_id,
            Card.name == CARD_NAME_TRADE,
        ).first()
        assert card_event_to_swap is not None, f"No se encontró la carta '{CARD_NAME_TRADE}' en el juego"

        # Guardamos el estado viejo
        old_ub = card_event_to_swap.ubication
        old_pid = card_event_to_swap.player_id
        old_do = card_event_to_swap.deck_order
        
        # Intercambio
        card_in_hand.ubication = old_ub
        card_in_hand.player_id = old_pid
        card_in_hand.deck_order = old_do
        
        card_event_to_swap.ubication = "HAND"
        card_event_to_swap.player_id = host.id
        card_event_to_swap.deck_order = None
        
        db_session.add_all([card_in_hand, card_event_to_swap])
        event_card = card_event_to_swap
    
    # 3. Poner turno del host
    full_game_in_db.current_turn = host.id
    db_session.commit()
    
    return host, host_token, other_player, event_card

@pytest.mark.asyncio
async def test_play_card_trade_success(
    client: TestClient, full_game_in_db: Game, db_session: Session, monkeypatch
):
    """
    Prueba el caso de éxito:
    Se consume la carta y se notifica por WS.
    """
    # --- SETUP ---
    host, host_token, other_player, event_card = setup_card_trade_test(
        client, db_session, full_game_in_db
    )
    game_id = full_game_in_db.id
    
    # Mocks de WS y PlayerService
    mock_ws = AsyncMock()
    monkeypatch.setattr("app.websocket.manager.websocket_manager.notify_card_trade", mock_ws)
    
    # Mockeamos el PlayerService: asegurarnos de que .name sea un string
    mock_player_host = MagicMock()
    mock_player_host.name = host.name
    mock_player_other = MagicMock()
    mock_player_other.name = other_player.name

    def get_player_info_mock(self, player_id):
        if player_id == host.id:
            return mock_player_host
        if player_id == other_player.id:
            return mock_player_other

    monkeypatch.setattr("app.player.services.PlayerService.get_info_player", get_player_info_mock)

    # --- ACT ---
    response = client.post(
        "/card/event/card-trade",
        json={"event_card_id": event_card.id, "player_id": other_player.id},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    # --- ASSERT ---
    assert response.status_code == 204
    
    # 1. Verificar carta de evento (consumida)
    db_session.refresh(event_card)
    assert event_card.ubication == "DISCARD"
    assert event_card.is_visible is True
    
    # 2. Verificar WebSocket (con los nombres correctos)
    mock_ws.assert_called_once_with(
        game_id, host.id, host.name, other_player.id, other_player.name, event_card.name
    )

@pytest.mark.asyncio
async def test_play_card_trade_fail_not_your_turn(
    client: TestClient, full_game_in_db: Game, db_session: Session
):
    """Prueba el fallo si no es el turno del jugador."""
    # --- SETUP ---
    host, host_token, other_player, event_card = setup_card_trade_test(
        client, db_session, full_game_in_db
    )
    
    # Cambiamos el turno al otro jugador
    full_game_in_db.current_turn = other_player.id
    db_session.commit()

    # --- ACT ---
    response = client.post(
        "/card/event/card-trade",
        json={"event_card_id": event_card.id, "player_id": other_player.id},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    # --- ASSERT ---
    assert response.status_code == 403
    assert response.json()["detail"] == "Not your turn"

@pytest.mark.asyncio
async def test_play_card_trade_fail_invalid_card_name(
    client: TestClient, full_game_in_db: Game, db_session: Session
):
    """Prueba el fallo si se usa una carta que no es 'Card trade'."""
    # --- SETUP ---
    host, host_token, other_player, _ = setup_card_trade_test(
        client, db_session, full_game_in_db
    )
    
    # Tomamos otra carta CUALQUIERA de la mano del host
    card_in_hand = db_session.query(Card).filter(
        Card.player_id == host.id, Card.name != CARD_NAME_TRADE
    ).first()
    assert card_in_hand is not None

    # --- ACT ---
    response = client.post(
        "/card/event/card-trade",
        json={"event_card_id": card_in_hand.id, "player_id": other_player.id},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    # --- ASSERT ---
    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid event card"

@pytest.mark.asyncio
async def test_play_card_trade_fail_target_not_found(
    client: TestClient, full_game_in_db: Game, db_session: Session
):
    """Prueba el fallo si el 'player_id' objetivo no existe."""
    # --- SETUP ---
    host, host_token, _, event_card = setup_card_trade_test(
        client, db_session, full_game_in_db
    )

    # --- ACT ---
    response = client.post(
        "/card/event/card-trade",
    json={"event_card_id": event_card.id, "player_id": 9999},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    # --- ASSERT ---
    assert response.status_code == 404
    assert response.json()["detail"] == "Target player not found"