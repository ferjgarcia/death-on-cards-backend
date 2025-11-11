# tests/card/endpoints/test_endpoint_get_card_draft.py

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from jose import jwt, JWTError
from app.card.models import Card
from app.game.models import Game
from app.player.models import Player
from sqlalchemy.orm import Session
from fastapi.testclient import TestClient
from app.player.services import PlayerService
from settings import SECRET_KEY, ALGORITHM

# ==============================================================================
# TESTS PARA: POST /card/get-draft
# ==============================================================================

def setup_draft_test(client: TestClient, db_session: Session, full_game_in_db: Game, make_hand_full: bool = False):
    """
    Helper para preparar el estado de la BD para los tests de draft.
    - ¡¡Inicia la partida!!
    - Pone el turno en el host.
    - Asegura que el host tenga 5 cartas (o 6 si 'make_hand_full' es True).
    - Devuelve el host, su token, y una carta válida del draft.
    """
    game_id = full_game_in_db.id
    host = next(p for p in full_game_in_db.player if p.is_host)
    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    start_response = client.post(
        "/games/start",  
        headers={"Authorization": f"Bearer {host_token}"}
    )
    assert start_response.status_code == 200, "El setup falló: no se pudo iniciar la partida"

    full_game_in_db.current_turn = host.id
    
    db_session.refresh(host) 
    
    hand_cards = db_session.query(Card).filter(
        Card.player_id == host.id, Card.ubication == "HAND"
    ).all()
    
    if make_hand_full:
        assert len(hand_cards) >= 6, f"El juego repartió {len(hand_cards)} cartas, se esperaban 6"

    if not make_hand_full:
        if len(hand_cards) >= 6:
            card_to_discard = hand_cards[0]
            card_to_discard.ubication = "DISCARD"
            db_session.add(card_to_discard)
            
    db_session.commit()

    draft_card = db_session.query(Card).filter(
        Card.game_id == game_id, Card.ubication == "DRAFT"
    ).first()
    
    assert draft_card is not None, "El setup falló, no hay cartas de draft"
    
    return host, host_token, draft_card

@pytest.mark.asyncio
async def test_draw_from_draft_success(
    client: TestClient, full_game_in_db: Game, db_session: Session, monkeypatch
):
    """
    Prueba el caso de éxito:
    Verifica que la carta se transfiere, el draft se repone 
    Y AMBAS notificaciones (tomada y rellenada) se envían.
    """
    host, host_token, draft_card = setup_draft_test(client, db_session, full_game_in_db)
    game_id = full_game_in_db.id
    
    next_deck_card = db_session.query(Card).filter(
        Card.game_id == game_id, Card.ubication == "DECK"
    ).order_by(Card.deck_order).first()
    assert next_deck_card is not None

    mock_player = MagicMock()
    mock_player.name = host.name
    monkeypatch.setattr(
        "app.player.services.PlayerService.get_info_player", 
        lambda s, p_id: mock_player
    )

    mock_ws_taken = AsyncMock()
    monkeypatch.setattr(
        "app.websocket.manager.websocket_manager.notify_card_taken_from_draft",
        mock_ws_taken
    )
    
    mock_ws_refilled = AsyncMock()
    monkeypatch.setattr(
        "app.websocket.manager.websocket_manager.notify_draft_refilled",
        mock_ws_refilled
    )
    response = client.post(
        "/card/get-draft",
        json={"card_id": draft_card.id},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    assert response.status_code == 200
    
    response_data = response.json()
    assert response_data["id"] == draft_card.id
    assert response_data["name"] == draft_card.name
    
    db_session.refresh(draft_card)
    assert draft_card.ubication == "HAND"
    assert draft_card.player_id == host.id
    
    db_session.refresh(next_deck_card)
    assert next_deck_card.ubication == "DRAFT"
    
    mock_ws_taken.assert_called_once_with(
        game_id, host.id, host.name, draft_card.name
    )
    
    new_card_data = [{"id": next_deck_card.id, "name": next_deck_card.name, "type": next_deck_card.type}]
    mock_ws_refilled.assert_called_once_with(
        game_id, new_card_data
    )

@pytest.mark.asyncio
async def test_draw_from_draft_fail_hand_full(
    client: TestClient, full_game_in_db: Game, db_session: Session
):
    """
    Prueba el fallo cuando la mano del jugador ya está llena (6 cartas).
    """
    host, host_token, draft_card = setup_draft_test(
        client, db_session, full_game_in_db, make_hand_full=True
    )

    response = client.post(
        "/card/get-draft",
        json={"card_id": draft_card.id},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Hand is full"


@pytest.mark.asyncio
async def test_draw_from_draft_fail_not_your_turn(
    client: TestClient, full_game_in_db: Game, db_session: Session
):
    """
    Prueba el fallo cuando no es el turno del jugador.
    """
    host, host_token, draft_card = setup_draft_test(client, db_session, full_game_in_db)
    
    other_player = next(p for p in full_game_in_db.player if not p.is_host)
    full_game_in_db.current_turn = other_player.id
    db_session.commit()

    response = client.post(
        "/card/get-draft",
        json={"card_id": draft_card.id},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Not your turn"


@pytest.mark.asyncio
async def test_draw_from_draft_fail_card_not_found(
    client: TestClient, full_game_in_db: Game, db_session: Session
):
    """
    Prueba el fallo cuando se pide un ID de carta que no existe 
    o no está en el draft (ej. una carta del mazo).
    """
    host, host_token, _ = setup_draft_test(client, db_session, full_game_in_db)
    
    deck_card = db_session.query(Card).filter(
        Card.game_id == full_game_in_db.id, Card.ubication == "DECK"
    ).first()
    assert deck_card is not None

    response_fake_id = client.post(
        "/card/get-draft",
        json={"card_id": 99999},
        headers={"Authorization": f"Bearer {host_token}"},
    )
    
    response_deck_card = client.post(
        "/card/get-draft",
        json={"card_id": deck_card.id},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    assert response_fake_id.status_code == 404
    assert response_fake_id.json()["detail"] == "Card not found in draft"
    
    assert response_deck_card.status_code == 404
    assert response_deck_card.json()["detail"] == "Card not found in draft"