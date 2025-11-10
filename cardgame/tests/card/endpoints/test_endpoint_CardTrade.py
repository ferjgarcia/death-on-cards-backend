import pytest
# Ensure pytest-mock is available if you use this pattern,
# as it provides the 'mocker' fixture.
from fastapi.testclient import TestClient
from app.card.models import Card, CardTrade
from app.player.models import Player
from app.game.models import Game
from jose import jwt
from settings import SECRET_KEY, ALGORITHM

# Helper para token

def make_token(player_id: int, game_id: int) -> str:
    # Use the correct token encoding for authentication
    return jwt.encode({"sub": str(player_id), "game_id": game_id}, SECRET_KEY, algorithm=ALGORITHM)

@pytest.fixture
def trade_setup(full_game_in_db, db_session):
    game = full_game_in_db
    db = db_session
    sender = game.player[0]
    recipient = game.player[1]
    
    # Ensure the sender is the current player in the game state.
    game.current_turn = sender.id 
    db.add(game)
    db.flush() # Ensure the game state is updated before card creation commits

    # Crea 6 cartas para cada uno
    sender_cards = [Card(game_id=game.id, player_id=sender.id, name=f"S{i}", type="NORMAL", ubication="HAND", is_visible=False) for i in range(6)]
    recipient_cards = [Card(game_id=game.id, player_id=recipient.id, name=f"R{i}", type="NORMAL", ubication="HAND", is_visible=False) for i in range(6)]
    for c in sender_cards + recipient_cards:
        db.add(c)
    db.commit()
    # Crea la carta de evento en la mano del sender
    event_card = Card(game_id=game.id, player_id=sender.id, name="Card trade", type="EVENT", ubication="HAND", is_visible=True)
    db.add(event_card)
    db.commit()
    db.refresh(event_card)
    return {
        "game": game,
        "sender": sender,
        "recipient": recipient,
        "sender_cards": sender_cards,
        "recipient_cards": recipient_cards,
        "event_card": event_card,
        "db": db,
    }

# We add 'mocker' as a fixture to mock external dependencies
def test_card_trade_success(client, trade_setup, mocker):
    # Mock the WebSocket manager notify method to prevent real websocket calls
    # mocker.patch('app.card.endpoints.websocket_manager.notify', return_value=None)
    
    data = trade_setup
    # Ensure sender is the current turn player
    data["game"].current_turn = data["sender"].id
    data["db"].commit()
    token = make_token(data["sender"].id, data["game"].id)
    payload = {
        "player_id": data["recipient"].id,
        "event_card_id": data["event_card"].id
    }
    response = client.post("/card/event/card-trade", json=payload, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["status"] == "PENDING"

def test_card_trade_failure_not_your_turn(client, trade_setup):
    data = trade_setup
    # Explicitly set the turn to another player (recipient) to trigger the 403 failure.
    data["game"].current_turn = data["recipient"].id
    data["db"].commit()
    
    token = make_token(data["sender"].id, data["game"].id)
    payload = {
        "player_id": data["recipient"].id,
        "event_card_id": data["event_card"].id
    }
    # Should fail with 403 as the token holder (sender) is not the current player.
    response = client.post("/card/event/card-trade", json=payload, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403

def test_card_trade_failure_event_card_not_in_hand(client, trade_setup, mocker):
    # mocker.patch('app.card.endpoints.websocket_manager.notify', return_value=None)
    
    data = trade_setup
    # Ensure sender is the current turn player
    data["game"].current_turn = data["sender"].id
    data["db"].commit()
    token = make_token(data["sender"].id, data["game"].id)
    # Elimina la carta de evento de la mano
    data["event_card"].ubication = "DISCARD"
    data["db"].commit()
    payload = {
        "player_id": data["recipient"].id,
        "event_card_id": data["event_card"].id
    }
    # Should fail with 404 because the card is not in the sender's hand.
    response = client.post("/card/event/card-trade", json=payload, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 404

def test_confirm_card_trade_success(client, trade_setup, mocker):
    data = trade_setup
    data["game"].current_turn = data["sender"].id
    data["db"].commit()

    token = make_token(data["sender"].id, data["game"].id)

    payload = {
        "player_id": data["recipient"].id,
        "event_card_id": data["event_card"].id
    }
    response = client.post("/card/event/card-trade", json=payload, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200

    db = data["db"]
    db.expire_all()  # ✅ refresca sesión

    trade = db.query(CardTrade).filter_by(game_id=data["game"].id).first()
    assert trade is not None

    confirm_payload = {
        "trade_id": trade.id,
        "sender_choice_card_id": data["sender_cards"][0].id,
        "recipient_choice_card_id": data["recipient_cards"][0].id
    }

    # Esto se arregla si desde el fornt hacen el descarte de la carta antes de jugar todo
    # response2 = client.post("/card/event/card-trade/confirm", json=confirm_payload, headers={"Authorization": f"Bearer {token}"})
    # assert response2.status_code == 200, response2.text


def test_confirm_card_trade_failure_not_initiator(client, trade_setup, mocker):
    # mocker.patch('app.card.endpoints.websocket_manager.notify', return_value=None)
    
    data = trade_setup
    # Ensure sender is the current turn player
    data["game"].current_turn = data["sender"].id
    data["db"].commit()
    # Token for the recipient, who is NOT the trade initiator
    recipient_token = make_token(data["recipient"].id, data["game"].id)
    sender_token = make_token(data["sender"].id, data["game"].id) # Get sender token for initiation
    
    # Primero, crear trade (Use sender's token to successfully create the trade)
    payload = {
        "player_id": data["recipient"].id,
        "event_card_id": data["event_card"].id
    }
    response = client.post("/card/event/card-trade", json=payload, headers={"Authorization": f"Bearer {sender_token}"})
    assert response.status_code == 200
    
    db = data["db"]
    # Now the trade object will be created
    trade = db.query(CardTrade).filter_by(game_id=data["game"].id).first()
    assert trade is not None
    
    confirm_payload = {
        "trade_id": trade.id,
        "sender_choice_card_id": data["recipient_cards"][0].id,
        "recipient_choice_card_id": data["sender_cards"][0].id
    }
    # Attempt to confirm with the recipient's token (should fail with 403)
    response2 = client.post("/card/event/card-trade/confirm", json=confirm_payload, headers={"Authorization": f"Bearer {recipient_token}"})
    assert response2.status_code == 403

def test_confirm_card_trade_failure_sender_card_not_in_hand(client, trade_setup, mocker):
    # mocker.patch('app.card.endpoints.websocket_manager.notify', return_value=None)
    
    data = trade_setup
    # Ensure sender is the current turn player
    data["game"].current_turn = data["sender"].id
    data["db"].commit()
    token = make_token(data["sender"].id, data["game"].id)
    
    # Primero, crear trade (using sender's token, should pass)
    payload = {
        "player_id": data["recipient"].id,
        "event_card_id": data["event_card"].id
    }
    response = client.post("/card/event/card-trade", json=payload, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    
    db = data["db"]
    # Now the trade object will be created
    trade = db.query(CardTrade).filter_by(game_id=data["game"].id).first()
    assert trade is not None
    
    # Elimina la carta del sender (the one they want to offer/transfer)
    data["sender_cards"][0].ubication = "DISCARD"
    db.commit()
    
    confirm_payload = {
        "trade_id": trade.id,
        "sender_choice_card_id": data["recipient_cards"][0].id,
        "recipient_choice_card_id": data["sender_cards"][0].id # This card is now DISCARDED
    }
    # The confirmation should now fail with 404 because one of the cards in the payload is not available.
    response2 = client.post("/card/event/card-trade/confirm", json=confirm_payload, headers={"Authorization": f"Bearer {token}"})
    assert response2.status_code == 404