"""Tests for the delay-escape endpoint."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.card.models import Card
from app.game.models import Game
from app.player.models import Player
from settings import SECRET_KEY, ALGORITHM
from jose import jwt
from unittest.mock import AsyncMock, patch
from fastapi import status


def setup_cards_in_discard(
    db: Session,
    game: Game,
    card_name: str,
    count: int,
    card_type: str = "DETECTIVE",
) -> list[int]:
    """Create and assign cards to the discard pile with proper discard_order."""
    card_ids = []
    
    # Get the current max discard_order
    max_order = (
        db.query(Card.discard_order)
        .filter(Card.game_id == game.id, Card.ubication == "DISCARD")
        .order_by(Card.discard_order.desc())
        .first()
    )
    
    start_order = (max_order[0] + 1) if max_order and max_order[0] is not None else 1
    
    for i in range(count):
        new_card = Card(
            game_id=game.id,
            player_id=None,
            name=card_name,
            type=card_type,
            ubication="DISCARD",
            is_visible=True,
            discard_order=start_order + i,
        )
        db.add(new_card)
        db.flush()
        card_ids.append(new_card.id)

    db.commit()
    return card_ids


def setup_event_card(
    db: Session,
    player: Player,
    card_name: str = "Delay the murderer's escape!"
) -> int:
    """Create an event card for the player."""
    event_card = Card(
        game_id=player.game_id,
        player_id=player.id,
        name=card_name,
        type="EVENT",
        ubication="HAND",
        is_visible=False,
    )
    db.add(event_card)
    db.flush()
    card_id = event_card.id
    db.commit()
    return card_id


# ==============================================================================
#  TESTS FOR DELAY ESCAPE ENDPOINT
# ==============================================================================


def test_delay_escape_success(
    client: TestClient,
    in_progress_game_in_db: Game,
    db_session: Session,
):
    """Test that a player can successfully return the last 5 discarded cards to the deck."""
    game_id = in_progress_game_in_db.id
    
    # Re-query the game to attach it to the current session
    game = db_session.query(Game).filter(Game.id == game_id).first()
    current_player = next((p for p in game.player if p.is_host), None)

    # Set current turn to current_player
    game.current_turn = current_player.id
    db_session.commit()

    # Create event card for current player
    event_card_id = setup_event_card(db_session, current_player)

    # Add 5 cards to discard pile
    discarded_card_ids = setup_cards_in_discard(
        db_session, game, "Tommy Beresford", 5, "DETECTIVE"
    )

    # Create token
    token = jwt.encode(
        {"sub": str(current_player.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    # Make the request
    response = client.post(
        "/card/event/delay-escape",
        json={
            "card_event_id": event_card_id,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200, f"Failed: {response.text}"
    response_data = response.json()
    
    # Verify that 5 cards were returned
    assert "delayed_cards" in response_data
    delayed_cards = response_data["delayed_cards"]
    assert len(delayed_cards) == 5

    # Verify cards are now in DECK pile with correct properties
    for card_id in discarded_card_ids:
        card_in_db = db_session.get(Card, card_id)
        assert card_in_db is not None
        assert card_in_db.ubication == "DECK"
        assert card_in_db.is_visible == False
        assert card_in_db.discard_order is None


def test_delay_escape_with_less_than_five_cards(
    client: TestClient,
    in_progress_game_in_db: Game,
    db_session: Session,
):
    """Test when discard pile has less than 5 cards."""
    game_id = in_progress_game_in_db.id
    
    # Re-query the game to attach it to the current session
    game = db_session.query(Game).filter(Game.id == game_id).first()
    current_player = next((p for p in game.player if p.is_host), None)

    # Set current turn
    game.current_turn = current_player.id
    db_session.commit()

    # Create event card
    event_card_id = setup_event_card(db_session, current_player)

    # Add only 3 cards to discard pile
    discarded_card_ids = setup_cards_in_discard(
        db_session, game, "Miss Marple", 3, "DETECTIVE"
    )

    token = jwt.encode(
        {"sub": str(current_player.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    response = client.post(
        "/card/event/delay-escape",
        json={
            "card_event_id": event_card_id,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200, f"Failed: {response.text}"
    response_data = response.json()
    
    # Should return only 3 cards
    assert "delayed_cards" in response_data
    assert len(response_data["delayed_cards"]) == 3

    # Verify all 3 cards are in DECK
    for card_id in discarded_card_ids:
        card_in_db = db_session.get(Card, card_id)
        assert card_in_db.ubication == "DECK"
        assert card_in_db.is_visible == False


def test_delay_escape_with_empty_discard_pile(
    client: TestClient,
    in_progress_game_in_db: Game,
    db_session: Session,
):
    """Test when discard pile is empty."""
    game_id = in_progress_game_in_db.id
    
    # Re-query the game to attach it to the current session
    game = db_session.query(Game).filter(Game.id == game_id).first()
    current_player = next((p for p in game.player if p.is_host), None)

    # Set current turn
    game.current_turn = current_player.id
    db_session.commit()

    # Create event card
    event_card_id = setup_event_card(db_session, current_player)

    # No cards in discard pile

    token = jwt.encode(
        {"sub": str(current_player.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    response = client.post(
        "/card/event/delay-escape",
        json={
            "card_event_id": event_card_id,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200, f"Failed: {response.text}"
    response_data = response.json()
    
    # Should return empty list
    assert "delayed_cards" in response_data
    assert len(response_data["delayed_cards"]) == 0


def test_delay_escape_not_your_turn(
    client: TestClient,
    in_progress_game_in_db: Game,
    db_session: Session,
):
    """Test that a player cannot use the event when it's not their turn."""
    game_id = in_progress_game_in_db.id
    
    # Re-query the game to attach it to the current session
    game = db_session.query(Game).filter(Game.id == game_id).first()
    other_player = next((p for p in game.player if p.is_host), None)
    current_player = next((p for p in game.player if not p.is_host), None)

    # Set turn to OTHER player
    game.current_turn = other_player.id
    db_session.commit()

    # Create event card for current player (who is NOT in turn)
    event_card_id = setup_event_card(db_session, current_player)

    # Add some cards to discard pile
    setup_cards_in_discard(db_session, game, "Tommy Beresford", 3, "DETECTIVE")

    token = jwt.encode(
        {"sub": str(current_player.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    response = client.post(
        "/card/event/delay-escape",
        json={
            "card_event_id": event_card_id,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403
    assert "Not your turn" in response.json()["detail"]


def test_delay_escape_game_not_found(
    client: TestClient,
    db_session: Session,
):
    """Test error when game doesn't exist."""
    invalid_game_id = 99999

    token = jwt.encode(
        {"sub": "1", "game_id": invalid_game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    response = client.post(
        "/card/event/delay-escape",
        json={
            "card_event_id": 1,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 404
    assert "Game not found" in response.json()["detail"]


def test_delay_escape_player_not_in_game(
    client: TestClient,
    in_progress_game_in_db: Game,
    db_session: Session,
):
    """Test error when player is not in the game."""
    game_id = in_progress_game_in_db.id
    invalid_player_id = 99999

    # Re-query the game to attach it to the current session
    game = db_session.query(Game).filter(Game.id == game_id).first()
    valid_player = game.player[0]
    event_card_id = setup_event_card(db_session, valid_player)

    token = jwt.encode(
        {"sub": str(invalid_player_id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    response = client.post(
        "/card/event/delay-escape",
        json={
            "card_event_id": event_card_id,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403
    assert "Player not in this game" in response.json()["detail"]


def test_delay_escape_event_card_not_found(
    client: TestClient,
    in_progress_game_in_db: Game,
    db_session: Session,
):
    """Test error when event card doesn't exist."""
    game_id = in_progress_game_in_db.id
    
    # Re-query the game to attach it to the current session
    game = db_session.query(Game).filter(Game.id == game_id).first()
    current_player = next((p for p in game.player if p.is_host), None)

    # Set current turn
    game.current_turn = current_player.id
    db_session.commit()

    invalid_event_card_id = 99999

    token = jwt.encode(
        {"sub": str(current_player.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    response = client.post(
        "/card/event/delay-escape",
        json={
            "card_event_id": invalid_event_card_id,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 404
    assert "Event card not found" in response.json()["detail"]


def test_delay_escape_invalid_event_card(
    client: TestClient,
    in_progress_game_in_db: Game,
    db_session: Session,
):
    """Test error when using a different event card (not 'Delay the murderer's escape!')."""
    game_id = in_progress_game_in_db.id
    
    # Re-query the game to attach it to the current session
    game = db_session.query(Game).filter(Game.id == game_id).first()
    current_player = next((p for p in game.player if p.is_host), None)

    # Set current turn
    game.current_turn = current_player.id
    db_session.commit()

    # Create a DIFFERENT event card (not "Delay the murderer's escape!")
    wrong_event_card_id = setup_event_card(db_session, current_player, "Another Victim")

    token = jwt.encode(
        {"sub": str(current_player.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    response = client.post(
        "/card/event/delay-escape",
        json={
            "card_event_id": wrong_event_card_id,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 400
    assert "Invalid event card" in response.json()["detail"]


def test_delay_escape_invalid_token(
    client: TestClient,
    in_progress_game_in_db: Game,
):
    """Test error when token is invalid."""
    invalid_token = "invalid.token.here"

    response = client.post(
        "/card/event/delay-escape",
        json={
            "card_event_id": 1,
        },
        headers={"Authorization": f"Bearer {invalid_token}"},
    )

    assert response.status_code == 401
    assert "Invalid token" in response.json()["detail"]


def test_delay_escape_with_more_than_five_cards(
    client: TestClient,
    in_progress_game_in_db: Game,
    db_session: Session,
):
    """Test that only the last 5 cards are returned when there are more than 5 in discard."""
    game_id = in_progress_game_in_db.id
    
    # Re-query the game to attach it to the current session
    game = db_session.query(Game).filter(Game.id == game_id).first()
    current_player = next((p for p in game.player if p.is_host), None)

    # Set current turn
    game.current_turn = current_player.id
    db_session.commit()

    # Create event card
    event_card_id = setup_event_card(db_session, current_player)

    # Add 10 cards to discard pile
    all_discarded_ids = setup_cards_in_discard(
        db_session, game, "Tommy Beresford", 10, "DETECTIVE"
    )

    # The last 5 should be the ones with higher discard_order
    last_five_ids = all_discarded_ids[-5:]
    first_five_ids = all_discarded_ids[:5]

    token = jwt.encode(
        {"sub": str(current_player.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    response = client.post(
        "/card/event/delay-escape",
        json={
            "card_event_id": event_card_id,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    response_data = response.json()
    
    # Only 5 cards should be returned
    assert len(response_data["delayed_cards"]) == 5

    # Verify the last 5 cards are in DECK
    for card_id in last_five_ids:
        card_in_db = db_session.get(Card, card_id)
        assert card_in_db.ubication == "DECK"
        assert card_in_db.is_visible == False
        assert card_in_db.discard_order is None

    # Verify the first 5 cards remain in DISCARD
    for card_id in first_five_ids:
        card_in_db = db_session.get(Card, card_id)
        assert card_in_db.ubication == "DISCARD"


def test_delay_escape_returns_correct_last_five(
    client: TestClient,
    in_progress_game_in_db: Game,
    db_session: Session,
):
    """Test that the correct last 5 cards (by discard_order) are returned."""
    game_id = in_progress_game_in_db.id
    
    # Re-query the game to attach it to the current session
    game = db_session.query(Game).filter(Game.id == game_id).first()
    current_player = next((p for p in game.player if p.is_host), None)

    # Set current turn
    game.current_turn = current_player.id
    db_session.commit()

    # Create event card
    event_card_id = setup_event_card(db_session, current_player)

    # Add 7 different cards to discard pile with different names to track them
    card_ids = []
    for i in range(7):
        ids = setup_cards_in_discard(
            db_session, game, f"Card_{i}", 1, "DETECTIVE"
        )
        card_ids.extend(ids)

    # The last 5 should be Card_2, Card_3, Card_4, Card_5, Card_6
    expected_last_five_ids = card_ids[-5:]
    expected_first_two_ids = card_ids[:2]

    token = jwt.encode(
        {"sub": str(current_player.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    response = client.post(
        "/card/event/delay-escape",
        json={
            "card_event_id": event_card_id,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    response_data = response.json()
    
    # Verify 5 cards returned
    assert len(response_data["delayed_cards"]) == 5

    # Verify the correct cards are in DECK
    for card_id in expected_last_five_ids:
        card_in_db = db_session.get(Card, card_id)
        assert card_in_db.ubication == "DECK"

    # Verify the first 2 cards remain in DISCARD
    for card_id in expected_first_two_ids:
        card_in_db = db_session.get(Card, card_id)
        assert card_in_db.ubication == "DISCARD"
