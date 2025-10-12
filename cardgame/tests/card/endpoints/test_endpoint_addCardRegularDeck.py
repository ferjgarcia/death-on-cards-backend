import pytest
from jose import jwt
from fastapi.testclient import TestClient
from settings import SECRET_KEY, ALGORITHM
from conftest import db_session, full_game_in_db, client
from unittest.mock import patch


# -----------------------------
# Helper: Create valid JWT token
# -----------------------------
def create_token(player_id: int, game_id: int):
    payload = {"sub": str(player_id), "game_id": game_id}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


# ------------------------------------------
# Success - player draws valid card
# ------------------------------------------
def test_add_card_draw_from_deck_success(client, full_game_in_db, db_session):
    """
    Verifies that the player can successfully draw a card from the deck (flow successful).
    This test covers the final lines of CardService.add_card().
    """
    from app.card.services import CardService
    from app.card.models import Card
    full_game_in_db.status = "IN_PROGRESS"
    db_session.commit()

    service = CardService(db_session)
    all_cards = service.create_deck_and_deal(full_game_in_db.id)
    if not all_cards:
        pytest.fail("No cards were created in the deck.")
    
    player = full_game_in_db.player[0]
    full_game_in_db.current_turn = player.id
    db_session.commit()

    token = create_token(player.id, full_game_in_db.id)
    
    #player = full_game_in_db.player[0]
    player_cards = db_session.query(Card).filter(
        Card.player_id == player.id, Card.ubication == "HAND"
    ).all()

    for c in player_cards[:2]:
        c.ubication = "DECK"
        c.player_id = None
    db_session.commit()

    #token = create_token(player.id, full_game_in_db.id)

    response = client.post(
        "/card/add",
        headers={"Authorization": f"Bearer {token}"},
        json={"count": 2},
    )
    
    assert response.status_code == 200
    data = response.json()

    assert "cards" in data
    assert "drawn_cards" in data["cards"]
    
    drawn_cards = data["cards"]["drawn_cards"]
    assert len(drawn_cards) == 2
    for card in drawn_cards:
        assert card["ubication"] == "HAND"
        assert card["is_visible"] is False
    
    assert "new_deck_count" in data["cards"]
    assert isinstance(data["cards"]["new_deck_count"][0]["count"], int)
    


# ------------------------------------------
# Invalid token (JWT failure)
# ------------------------------------------
def test_add_card_invalid_token(client):
    response = client.post(
        "/card/add",
        headers={"Authorization": "Bearer invalid.token"},
        json={"count": 1},
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid token"


# ------------------------------------------
# Game does not exist
# ------------------------------------------
def test_add_card_game_not_found(client, full_game_in_db):
    player = full_game_in_db.player[0]
    fake_game_id = 9999
    token = create_token(player.id, fake_game_id)

    response = client.post(
        "/card/add",
        headers={"Authorization": f"Bearer {token}"},
        json={"count": 1},
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Game not found"


# ------------------------------------------
# Player does not belong to the game
# ------------------------------------------
def test_add_card_player_not_in_game(client, full_game_in_db, db_session):
    from app.player.models import Player
    from datetime import date
    full_game_in_db.status = "IN_PROGRESS"
    db_session.commit()

    # Creamos un jugador ajeno
    outsider = Player(
        name="Intruso",
        avatar_id=1,
        birthday=date.today(),
        rol="DETECTIVE",
        is_host=False,
        game_id=4,
    )
    db_session.add(outsider)
    db_session.commit()

    token = create_token(outsider.id, full_game_in_db.id)

    response = client.post(
        "/card/add",
        headers={"Authorization": f"Bearer {token}"},
        json={"count": 1},
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "Player not in this game"


# ------------------------------------------
# Invalid quantity (you already have 6 cards)
# ------------------------------------------
def test_add_card_invalid_quantity(client, full_game_in_db, db_session):
    from app.card.services import CardService
    from app.card.models import Card
    full_game_in_db.status = "IN_PROGRESS"
    db_session.commit()

    service = CardService(db_session)
    all_cards = service.create_deck_and_deal(full_game_in_db.id)
    if not all_cards:
        pytest.fail("No cards were created in the deck.")
    player = full_game_in_db.player[0]
    full_game_in_db.current_turn = player.id
    db_session.commit()

    token = create_token(player.id, full_game_in_db.id)

    #player = full_game_in_db.player[0]

    cards = db_session.query(Card).filter(Card.game_id == full_game_in_db.id).limit(6).all()
    for c in cards:
        c.player_id = player.id
        c.ubication = "HAND"
    db_session.commit()

    #token = create_token(player.id, full_game_in_db.id)

    response = client.post(
        "/card/add",
        headers={"Authorization": f"Bearer {token}"},
        json={"count": 1},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid card quantity"

@patch("app.card.endpoints.CardService")
@patch("app.card.endpoints.jwt.decode")
def test_add_card_internal_server_error(mock_jwt_decode, mock_card_service, client: TestClient):
    """
    Covers the 'except Exception' branch of the endpoint -> returns 500 with 'Internal error: ...'
    """
    mock_jwt_decode.return_value = {"sub": "1", "game_id": 1}

    mock_instance = mock_card_service.return_value
    mock_instance.add_card.side_effect = Exception("simulated failure")

    response = client.post(
        "/card/add",
        headers={"Authorization": "Bearer fake_token"},
        json={"count": 1},
    )

    assert response.status_code == 500
    assert "Internal error: simulated failure" in response.json()["detail"]

def test_add_card_not_enough_deck(client, full_game_in_db, db_session):
    """
    Covers the branch in CardService where there are not enough cards in the deck -> 409.
    """
    from app.card.models import Card
    full_game_in_db.status = "IN_PROGRESS"
    db_session.commit()

    game = full_game_in_db
    
    player = full_game_in_db.player[0]
    full_game_in_db.current_turn = player.id
    db_session.commit()

    token = create_token(player.id, full_game_in_db.id)

    db_session.query(Card).filter(Card.player_id == player.id).delete()
    db_session.commit()

    single = Card(name="CardForTest", type="EVENT", ubication="DECK", is_visible = False ,game_id=game.id)
    db_session.add(single)
    db_session.commit()

    response = client.post(
        "/card/add",
        headers={"Authorization": f"Bearer {token}"},
        json={"count": 2},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Not enough cards in deck"

def test_add_card_game_not_active(client, full_game_in_db, db_session):
    from app.card.services import CardService
    full_game_in_db.status = "FINISHED"
    db_session.commit()
    
    player = full_game_in_db.player[0]
    full_game_in_db.current_turn = player.id
    db_session.commit()
    
    token = create_token(player.id, full_game_in_db.id)
    
    response = client.post(
        "/card/add",
        headers={"Authorization": f"Bearer {token}"},
        json={"count": 1},
    )
    
    assert response.status_code == 409
    assert response.json()["detail"] == "Game not active"

def test_add_card_not_your_turn(client, full_game_in_db, db_session):
    from app.card.services import CardService
    full_game_in_db.status = "IN_PROGRESS"
    full_game_in_db.current_turn = 9999  # Otro jugador
    db_session.commit()
    
    player = full_game_in_db.player[0]
    token = create_token(player.id, full_game_in_db.id)
    
    response = client.post(
        "/card/add",
        headers={"Authorization": f"Bearer {token}"},
        json={"count": 1},
    )
    
    assert response.status_code == 403
    assert response.json()["detail"] == "Not your turn"
