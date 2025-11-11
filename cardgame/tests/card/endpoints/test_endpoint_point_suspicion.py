# tests/card/endpoints/test_endpoint_point_suspicion.py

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
from app.websocket.manager import websocket_manager

CARD_NAME_SUSPICION = "Point your suspicions"

@pytest.fixture(autouse=True)
def clear_votes_before_each_test():

    websocket_manager.active_votes = {}
    yield
    websocket_manager.active_votes = {}

def setup_suspicion_test(
    client: TestClient, db_session: Session, full_game_in_db: Game
):

    game_id = full_game_in_db.id
    host = next(p for p in full_game_in_db.player if p.is_host)
    non_hosts = [p for p in full_game_in_db.player if not p.is_host]
    other_player = non_hosts[0]
    third_player = non_hosts[1] if len(non_hosts) > 1 else None
    
    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    other_token = jwt.encode(
        {"sub": str(other_player.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    third_token = None
    if third_player is not None:
        third_token = jwt.encode(
            {"sub": str(third_player.id), "game_id": game_id},
            SECRET_KEY,
            algorithm=ALGORITHM,
        )

    start_response = client.post("/games/start", headers={"Authorization": f"Bearer {host_token}"})
    assert start_response.status_code == 200
    
    db_session.refresh(host) 
    db_session.refresh(other_player)

    card_in_hand = host.cards[0]
    card_event = db_session.query(Card).filter(
        Card.game_id == game_id,
        Card.name == CARD_NAME_SUSPICION,
    ).first()
    assert card_event is not None, f"No se encontró la carta '{CARD_NAME_SUSPICION}' en el juego"

    old_ub = card_event.ubication
    old_pid = card_event.player_id
    old_do = card_event.deck_order
    
    card_in_hand.ubication = old_ub
    card_in_hand.player_id = old_pid
    card_in_hand.deck_order = old_do
    
    card_event.ubication = "HAND"
    card_event.player_id = host.id
    card_event.deck_order = None

    full_game_in_db.current_turn = host.id
    db_session.commit()
    
    return host, host_token, other_player, other_token, third_player, third_token, card_event

@pytest.mark.asyncio
async def test_point_suspicion_full_flow_success(
    client: TestClient, full_game_in_db: Game, db_session: Session, monkeypatch
):

    host, host_token, other, other_token, third, third_token, event_card = setup_suspicion_test(
        client, db_session, full_game_in_db
    )
    game_id = full_game_in_db.id

    mock_ws_started = AsyncMock()
    monkeypatch.setattr("app.websocket.manager.websocket_manager.notify_point_suspicious_started", mock_ws_started)
    
    mock_ws_result = AsyncMock()
    monkeypatch.setattr("app.websocket.manager.websocket_manager.notify_suspicion_result", mock_ws_result)

    mock_player_host = MagicMock()
    mock_player_host.name = host.name
    
    mock_player_other = MagicMock()
    mock_player_other.name = other.name

    def get_player_info_mock(self, player_id):
        if player_id == host.id:
            return mock_player_host
        if player_id == other.id:
            return mock_player_other
        return MagicMock() 

    monkeypatch.setattr("app.player.services.PlayerService.get_info_player", get_player_info_mock)

    response_p1_play = client.post(
        "/card/event/point-suspicion",
        json={"phase": 1, "card_event_id": event_card.id},
        headers={"Authorization": f"Bearer {host_token}"},
    )
 
    assert response_p1_play.status_code == 200
    assert response_p1_play.json() == {"detail": "Suspicion event started. Waiting for votes."}

    mock_ws_started.assert_called_once_with(game_id, host.id, host.name)
    
    db_session.refresh(event_card)
    assert event_card.ubication == "DISCARD"

    response_p1_vote = client.post(
        "/card/event/point-suspicion",
        json={"phase": 2, "player_selected_id": other.id}, 
        headers={"Authorization": f"Bearer {host_token}"},
    )

    assert response_p1_vote.status_code == 200
    assert response_p1_vote.json() == {"detail": "Vote received. Waiting for other players."}
    mock_ws_result.assert_not_called() 

    response_p2_vote = client.post(
        "/card/event/point-suspicion",
        json={"phase": 2, "player_selected_id": other.id}, 
        headers={"Authorization": f"Bearer {other_token}"},
    )

    assert response_p2_vote.status_code == 200
    assert response_p2_vote.json() == {"detail": "Vote received. Waiting for other players."}

    response_p3_vote = client.post(
        "/card/event/point-suspicion",
        json={"phase": 2, "player_selected_id": other.id}, 
        headers={"Authorization": f"Bearer {third_token}"},
    )

    assert response_p3_vote.status_code == 200
    assert response_p3_vote.json() == {"detail": "Vote complete. Result notified."}

    mock_ws_result.assert_called_once_with(
        game_id, other.id, other.name, 3
    )

    assert websocket_manager.get_votes(game_id) == {}


@pytest.mark.asyncio
async def test_point_suspicion_fail_already_voted(
    client: TestClient, full_game_in_db: Game, db_session: Session
):
    """
    Prueba el fallo (409) cuando un jugador intenta votar dos veces.
    """

    host, host_token, other, other_token, third, third_token, event_card = setup_suspicion_test(
        client, db_session, full_game_in_db
    )
 
    client.post(
        "/card/event/point-suspicion",
        json={"card_event_id": event_card.id},
        headers={"Authorization": f"Bearer {host_token}"},
    )
 
    client.post(
        "/card/event/point-suspicion",
        json={"phase": 2, "player_selected_id": other.id},
        headers={"Authorization": f"Bearer {host_token}"},
    )
    
    response_vote_2 = client.post(
        "/card/event/point-suspicion",
        json={"phase": 2, "player_selected_id": other.id},
        headers={"Authorization": f"Bearer {host_token}"}, 
    )

    assert response_vote_2.status_code == 409
    assert response_vote_2.json()["detail"] == "Player has already voted"


@pytest.mark.asyncio
async def test_point_suspicion_fail_missing_fields(
    client: TestClient, full_game_in_db: Game, db_session: Session
):
    """Prueba el fallo (400) si faltan campos en el JSON."""
    host, host_token, other, other_token, third, third_token, _ = setup_suspicion_test(
        client, db_session, full_game_in_db
    )

    response_f1 = client.post(
        "/card/event/point-suspicion",
        json={"phase": 1},
        headers={"Authorization": f"Bearer {host_token}"},
    )
    
    response_f2 = client.post(
        "/card/event/point-suspicion",
        json={"phase": 2},
        headers={"Authorization": f"Bearer {host_token}"},
    )
    
    assert response_f1.status_code == 400
    assert response_f1.json()["detail"] == "Missing card_event_id for phase 1"
    
    assert response_f2.status_code == 400
    assert response_f2.json()["detail"] == "Missing player_selected_id for phase 2"