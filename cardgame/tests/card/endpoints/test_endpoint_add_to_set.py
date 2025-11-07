# tests/card/endpoints/test_endpoint_add_to_set.py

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

CARD_MARPLE = "Miss Marple"
CARD_POIROT = "Hercule Poirot"
CARD_ADRIANE = "Adriane OLiver"
CARD_HARLEY = "Harley Quin Wildcard"
CARD_TOMMY = "Tommy Beresford"
CARD_TUPPENCE = "Tuppence Beresford"

def create_card(db: Session, game_id: int, player_id: int, name: str, ubication: str, set_id: int = None):
    card_type = CardType.DETECTIVE if name not in ["Not so fast..."] else CardType.INSTANT
    
    card = Card(
        name=name,
        type=card_type,
        game_id=game_id,
        player_id=player_id,
        ubication=ubication,
        is_visible=(ubication == "SET"),
        set_id=set_id
    )
    db.add(card)
    return card

def setup_add_to_set_test(
    client: TestClient, db_session: Session, full_game_in_db: Game
):
    game_id = full_game_in_db.id
    host = next(p for p in full_game_in_db.player if p.is_host)
    other_player = next(p for p in full_game_in_db.player if not p.is_host)
    
    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    start_response = client.post("/games/start", headers={"Authorization": f"Bearer {host_token}"})
    assert start_response.status_code == 200
    
    db_session.query(Card).filter(Card.ubication == "HAND").delete()
    db_session.commit()

    set_1_cards = [
        create_card(db_session, game_id, host.id, CARD_MARPLE, "SET", 1),
        create_card(db_session, game_id, host.id, CARD_MARPLE, "SET", 1)
    ]
    
    set_2_cards = [
        create_card(db_session, game_id, host.id, CARD_TOMMY, "SET", 2)
    ]

    set_3_cards = [
        create_card(db_session, game_id, other_player.id, CARD_POIROT, "SET", 3)
    ]
    
    cards_in_hand = {
        "marple": create_card(db_session, game_id, host.id, CARD_MARPLE, "HAND"),
        "adriane": create_card(db_session, game_id, host.id, CARD_ADRIANE, "HAND"),
        "harley": create_card(db_session, game_id, host.id, CARD_HARLEY, "HAND"),
        "poirot": create_card(db_session, game_id, host.id, CARD_POIROT, "HAND"),
        "tuppence": create_card(db_session, game_id, host.id, CARD_TUPPENCE, "HAND"),
    }
    
    full_game_in_db.current_turn = host.id
    db_session.commit()
    
    return host, host_token, cards_in_hand

@pytest.mark.asyncio
async def test_add_to_set_success_normal_detective(
    client: TestClient, full_game_in_db: Game, db_session: Session, monkeypatch
):
    
    host, host_token, cards_in_hand = setup_add_to_set_test(client, db_session, full_game_in_db)
    card_to_add = cards_in_hand["marple"]
    set_id = 1 

    mock_ws = AsyncMock()
    monkeypatch.setattr("app.websocket.manager.websocket_manager.notify_added_to_set", mock_ws)

    mock_player = MagicMock()
    mock_player.name = host.name
    monkeypatch.setattr("app.player.services.PlayerService.get_info_player", lambda s, p_id: mock_player)

    response = client.post(
        "/card/set/add-card",
        json={"card_id": card_to_add.id, "set_id": set_id},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    assert response.status_code == 200
    assert response.json()["id"] == card_to_add.id
    
    db_session.refresh(card_to_add)
    assert card_to_add.ubication == "SET"
    assert card_to_add.set_id == set_id
    assert card_to_add.is_visible == True
    
    mock_ws.assert_called_once_with(
        full_game_in_db.id, host.id, host.name, card_to_add.name, set_id
    )

@pytest.mark.asyncio
async def test_add_to_set_success_adriane_oliver(
    client: TestClient, full_game_in_db: Game, db_session: Session, monkeypatch
):
    host, host_token, cards_in_hand = setup_add_to_set_test(client, db_session, full_game_in_db)
    card_to_add = cards_in_hand["adriane"]
    set_id = 1 
    
    mock_ws = AsyncMock()
    monkeypatch.setattr("app.websocket.manager.websocket_manager.notify_added_to_set", mock_ws)
    mock_player = MagicMock(name=host.name)
    monkeypatch.setattr("app.player.services.PlayerService.get_info_player", lambda s, p_id: mock_player)

    response = client.post(
        "/card/set/add-card",
        json={"card_id": card_to_add.id, "set_id": set_id},
        headers={"Authorization": f"Bearer {host_token}"},
    )
    
    assert response.status_code == 200
    db_session.refresh(card_to_add)
    assert card_to_add.ubication == "SET"
    assert card_to_add.set_id == set_id

@pytest.mark.asyncio
async def test_add_to_set_success_beresford(
    client: TestClient, full_game_in_db: Game, db_session: Session, monkeypatch
):
    host, host_token, cards_in_hand = setup_add_to_set_test(client, db_session, full_game_in_db)
    card_to_add = cards_in_hand["tuppence"]
    set_id = 2 
    
    mock_ws = AsyncMock()
    monkeypatch.setattr("app.websocket.manager.websocket_manager.notify_added_to_set", mock_ws)
    mock_player = MagicMock(name=host.name)
    monkeypatch.setattr("app.player.services.PlayerService.get_info_player", lambda s, p_id: mock_player)

    response = client.post(
        "/card/set/add-card",
        json={"card_id": card_to_add.id, "set_id": set_id},
        headers={"Authorization": f"Bearer {host_token}"},
    )
    
    assert response.status_code == 200
    db_session.refresh(card_to_add)
    assert card_to_add.ubication == "SET"
    assert card_to_add.set_id == set_id

@pytest.mark.asyncio
async def test_add_to_set_fail_harley_quin(
    client: TestClient, full_game_in_db: Game, db_session: Session
):
    host, host_token, cards_in_hand = setup_add_to_set_test(client, db_session, full_game_in_db)
    card_to_add = cards_in_hand["harley"]
    set_id = 1 

    response = client.post(
        "/card/set/add-card",
        json={"card_id": card_to_add.id, "set_id": set_id},
        headers={"Authorization": f"Bearer {host_token}"},
    )
    
    assert response.status_code == 400
    assert "Cannot add a Harley Quin Wildcard" in response.json()["detail"]
    db_session.refresh(card_to_add)
    assert card_to_add.ubication == "HAND" 

@pytest.mark.asyncio
async def test_add_to_set_fail_wrong_detective(
    client: TestClient, full_game_in_db: Game, db_session: Session
):
    host, host_token, cards_in_hand = setup_add_to_set_test(client, db_session, full_game_in_db)
    card_to_add = cards_in_hand["poirot"]
    set_id = 1 

    response = client.post(
        "/card/set/add-card",
        json={"card_id": card_to_add.id, "set_id": set_id},
        headers={"Authorization": f"Bearer {host_token}"},
    )
    
    assert response.status_code == 400
    assert f"Cannot add '{CARD_POIROT}' to a set of '{CARD_MARPLE}'" in response.json()["detail"]
    db_session.refresh(card_to_add)
    assert card_to_add.ubication == "HAND"

@pytest.mark.asyncio
async def test_add_to_set_fail_not_your_set(
    client: TestClient, full_game_in_db: Game, db_session: Session
):
    host, host_token, cards_in_hand = setup_add_to_set_test(client, db_session, full_game_in_db)
    card_to_add = cards_in_hand["poirot"]
    set_id = 3 

    response = client.post(
        "/card/set/add-card",
        json={"card_id": card_to_add.id, "set_id": set_id},
        headers={"Authorization": f"Bearer {host_token}"},
    )
    
    assert response.status_code == 404
    assert "Set not found or does not belong to you" in response.json()["detail"]