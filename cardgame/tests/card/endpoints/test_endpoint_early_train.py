# tests/card/endpoints/test_endpoint_early_train.py

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from jose import jwt
from app.card.models import Card
from app.game.models import Game
from app.player.models import Player
from sqlalchemy.orm import Session
from fastapi.testclient import TestClient
from settings import SECRET_KEY, ALGORITHM

# Nombre exacto de la carta
CARD_NAME_EARLY_TRAIN = "Early train to paddington"

def setup_early_train_test(
    client: TestClient, db_session: Session, full_game_in_db: Game
):
    """
    Helper para preparar el estado de la BD para este test.
    - Inicia la partida (para repartir cartas).
    - Le da la carta "Early train..." al host (¡la busca donde esté!)
    - Pone el turno en el host.
    """
    game_id = full_game_in_db.id
    host = next(p for p in full_game_in_db.player if p.is_host)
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

    # --- INICIO DEL ARREGLO (Setup robusto) ---
    
    # 2. Darle la carta de evento al host
    
    # Primero, ver si el host YA la tiene (por suerte del shuffle)
    card_event_in_hand = db_session.query(Card).filter(
        Card.player_id == host.id,
        Card.name == CARD_NAME_EARLY_TRAIN
    ).first()
    
    if card_event_in_hand:
        # ¡Perfecto! Ya la tiene.
        event_card_to_return = card_event_in_hand
    else:
        # No la tiene. Hay que buscarla y hacer el intercambio.
        
        # Tomamos una carta 'basura' de su mano para intercambiar
        # (Nos aseguramos de no tomar OTRA carta de evento por error)
        card_in_hand = db_session.query(Card).filter(
            Card.player_id == host.id, Card.type != "EVENT"
        ).first()
        if not card_in_hand: # Si solo tiene cartas de evento
             card_in_hand = host.cards[0]
        
        # Buscamos la carta de evento DONDE SEA (DECK, DRAFT, otra mano)
        card_event_to_swap = db_session.query(Card).filter(
            Card.game_id == game_id,
            Card.name == CARD_NAME_EARLY_TRAIN,
        ).first()
        
        assert card_event_to_swap is not None, "No se encontró la carta de evento EN NINGUN LADO"

        # Guardamos el estado viejo de la carta de evento para dárselo a la 'card_in_hand'
        old_ubication = card_event_to_swap.ubication
        old_player_id = card_event_to_swap.player_id
        old_deck_order = card_event_to_swap.deck_order
        
        # Intercambio:
        card_in_hand.ubication = old_ubication
        card_in_hand.player_id = old_player_id
        card_in_hand.deck_order = old_deck_order
        
        card_event_to_swap.ubication = "HAND"
        card_event_to_swap.player_id = host.id
        card_event_to_swap.deck_order = None
        
        db_session.add_all([card_in_hand, card_event_to_swap])
        event_card_to_return = card_event_to_swap
    
    # --- FIN DEL ARREGLO ---

    # 3. Poner turno del host
    full_game_in_db.current_turn = host.id
    db_session.commit()
    
    return host, host_token, event_card_to_return


@pytest.mark.asyncio
async def test_play_early_train_success_full_deck(
    client: TestClient, full_game_in_db: Game, db_session: Session, monkeypatch
):
    """
    Prueba el caso de éxito (Regla 1): 
    Se mueven 6 cartas del mazo al descarte.
    """
    # --- SETUP ---
    host, host_token, event_card = setup_early_train_test(client, db_session, full_game_in_db)
    game_id = full_game_in_db.id
    
    cards_to_be_moved = db_session.query(Card).filter(
        Card.game_id == game_id, Card.ubication == "DECK", Card.name != "Murderer escapes!"
    ).order_by(Card.deck_order).limit(6).all()
    
    assert len(cards_to_be_moved) >= 6, "El mazo no tiene 6 cartas para mover"
    # Tomamos las 6 primeras
    cards_to_be_moved = cards_to_be_moved[:6]
    last_card_to_move = cards_to_be_moved[-1] 
    
    # Mocks
    mock_ws = AsyncMock()
    monkeypatch.setattr("app.websocket.manager.websocket_manager.notify_early_train_to_paddington", mock_ws)
    
    mock_player = MagicMock()
    mock_player.name = host.name
    monkeypatch.setattr("app.player.services.PlayerService.get_info_player", lambda s, p_id: mock_player)

    # --- ACT ---
    response = client.post(
        "/card/event/early-train",
        json={"card_event_id": event_card.id},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    # --- ASSERT ---
    assert response.status_code == 200
    assert response.json() == {"detail": "6 cards moved to discard."}
    
    db_session.refresh(event_card)
    assert event_card.ubication == "DISCARD"
    assert event_card.is_visible == False 
    
    for card in cards_to_be_moved:
        db_session.refresh(card)
        assert card.ubication == "DISCARD"
        assert card.discard_order > event_card.discard_order
    
    db_session.refresh(last_card_to_move)
    assert last_card_to_move.is_visible == True
    
    mock_ws.assert_called_once_with(
        game_id, host.id, host.name, 6
    )

@pytest.mark.asyncio
async def test_play_early_train_success_partial_deck(
    client: TestClient, full_game_in_db: Game, db_session: Session, monkeypatch
):
    """
    Prueba el caso límite (Regla 2): 
    Quedan menos de 6 cartas (ej: 4) y la de "escape".
    Se mueven solo 4.
    """
    # --- SETUP ---
    host, host_token, event_card = setup_early_train_test(client, db_session, full_game_in_db)
    game_id = full_game_in_db.id
    
    cards_to_keep = db_session.query(Card.id).filter(
        Card.game_id == game_id, Card.ubication == "DECK", Card.name != "Murderer escapes!"
    ).order_by(Card.deck_order).limit(4).scalar_subquery()
    
    card_murderer_escapes = db_session.query(Card).filter(
        Card.game_id == game_id, Card.name == "Murderer escapes!"
    ).first()
    assert card_murderer_escapes is not None
    
    db_session.query(Card).filter(
        Card.game_id == game_id,
        Card.ubication == "DECK",
        Card.name != "Murderer escapes!",
        Card.id.notin_(cards_to_keep)
    ).delete()
    db_session.commit()
    
    # Mocks
    mock_ws = AsyncMock()
    monkeypatch.setattr("app.websocket.manager.websocket_manager.notify_early_train_to_paddington", mock_ws)
    mock_player = MagicMock()
    mock_player.name = host.name
    monkeypatch.setattr("app.player.services.PlayerService.get_info_player", lambda s, p_id: mock_player)

    # --- ACT ---
    response = client.post(
        "/card/event/early-train",
        json={"card_event_id": event_card.id},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    # --- ASSERT ---
    assert response.status_code == 200
    assert response.json() == {"detail": "4 cards moved to discard."} 
    
    db_session.refresh(card_murderer_escapes)
    assert card_murderer_escapes.ubication == "DECK"
    
    mock_ws.assert_called_once_with(
        game_id, host.id, host.name, 4
    )

@pytest.mark.asyncio
async def test_play_early_train_success_empty_deck(
    client: TestClient, full_game_in_db: Game, db_session: Session, monkeypatch
):
    """
    Prueba el caso límite (Regla 2): 
    El mazo está vacío (solo queda "escape"). Se mueven 0 cartas.
    """
    # --- SETUP ---
    host, host_token, event_card = setup_early_train_test(client, db_session, full_game_in_db)
    game_id = full_game_in_db.id
    
    db_session.query(Card).filter(
        Card.game_id == game_id,
        Card.ubication == "DECK",
        Card.name != "Murderer escapes!",
    ).delete()
    db_session.commit()
    
    # Mocks
    mock_ws = AsyncMock()
    monkeypatch.setattr("app.websocket.manager.websocket_manager.notify_early_train_to_paddington", mock_ws)
    mock_player = MagicMock()
    mock_player.name = host.name
    monkeypatch.setattr("app.player.services.PlayerService.get_info_player", lambda s, p_id: mock_player)

    # --- ACT ---
    response = client.post(
        "/card/event/early-train",
        json={"card_event_id": event_card.id},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    # --- ASSERT ---
    assert response.status_code == 200
    assert response.json() == {"detail": "0 cards moved to discard."}
    
    db_session.refresh(event_card)
    assert event_card.ubication == "DISCARD"
    assert event_card.is_visible == True
    
    mock_ws.assert_called_once_with(
        game_id, host.id, host.name, 0
    )

@pytest.mark.asyncio
async def test_play_early_train_fail_invalid_card(
    client: TestClient, full_game_in_db: Game, db_session: Session
):
    """
    Prueba el fallo si la carta no es "Early Train..." o no está en la mano.
    """
    # --- SETUP ---
    host, host_token, _ = setup_early_train_test(client, db_session, full_game_in_db)
    
    # 1. Intentar usar una carta que SÍ tiene pero NO es la correcta
    card_in_hand = db_session.query(Card).filter(
        Card.player_id == host.id, Card.name != CARD_NAME_EARLY_TRAIN
    ).first()
    assert card_in_hand is not None

    response_wrong_name = client.post(
        "/card/event/early-train",
        json={"card_event_id": card_in_hand.id},
        headers={"Authorization": f"Bearer {host_token}"},
    )
    
    # 2. Intentar usar una carta que es "Early Train" pero está en el DRAFT
    card_in_draft = db_session.query(Card).filter(
        Card.game_id == full_game_in_db.id,
        Card.name == CARD_NAME_EARLY_TRAIN,
        Card.ubication == "DRAFT"
    ).first()
    
    if not card_in_draft:
        card_in_draft = Card(
            game_id=full_game_in_db.id,
            name=CARD_NAME_EARLY_TRAIN,
            ubication="DRAFT",
            type="EVENT",
            is_visible=True  # <--- ¡¡AQUÍ ESTÁ EL ARREGLO!!
        )
        db_session.add(card_in_draft)
        db_session.commit()

    response_wrong_ubication = client.post(
        "/card/event/early-train",
        json={"card_event_id": card_in_draft.id}, 
        headers={"Authorization": f"Bearer {host_token}"},
    )

    # --- ASSERT ---
    assert response_wrong_name.status_code == 400
    assert response_wrong_name.json()["detail"] == "Invalid event card"
    
    assert response_wrong_ubication.status_code == 400
    assert response_wrong_ubication.json()["detail"] == "Invalid event card"