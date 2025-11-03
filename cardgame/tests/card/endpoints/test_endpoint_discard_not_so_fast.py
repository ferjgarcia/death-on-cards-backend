"""Tests for the discard-not-so-fast endpoint."""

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


def setup_cards_in_hand(
    db: Session,
    player: Player,
    card_name: str,
    count: int,
    card_type: str = "INSTANT",
) -> list[int]:
    """Create and assign cards to a player's hand."""
    card_ids = []
    for _ in range(count):
        new_card = Card(
            game_id=player.game_id,
            player_id=player.id,
            name=card_name,
            type=card_type,
            ubication="HAND",
            is_visible=False,
        )
        db.add(new_card)
        db.flush()
        card_ids.append(new_card.id)

    db.commit()
    return card_ids


def setup_event_card(
    db: Session,
    player: Player,
    card_name: str = "Cards off the table"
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
#  TESTS FOR DISCARD Not so fast... ENDPOINT
# ==============================================================================


@patch("app.card.endpoints.websocket_manager.notify_discard_not_so_fast", new_callable=AsyncMock)
def test_discard_not_so_fast_success(
    mock_notify: AsyncMock,
    client: TestClient,
    in_progress_game_in_db: Game,
    db_session: Session,
):
    """Test that a player can successfully force another player to discard all 'Not so fast...' cards."""
    game_id = in_progress_game_in_db.id
    
    # Re-query the game to attach it to the current session
    game = db_session.query(Game).filter(Game.id == game_id).first()
    current_player = next((p for p in game.player if p.is_host), None)
    target_player = next((p for p in game.player if not p.is_host), None)

    # Set current turn to current_player
    game.current_turn = current_player.id
    db_session.commit()

    # Create event card for current player
    event_card_id = setup_event_card(db_session, current_player)

    # Give target player 2 "Not so fast..." cards
    not_so_fast_ids = setup_cards_in_hand(
        db_session, target_player, "Not so fast...", 2, "INSTANT"
    )

    # Create token
    token = jwt.encode(
        {"sub": str(current_player.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    # Make the request
    response = client.post(
        "/card/event/discard-not-so-fast",
        json={
            "event_card_id": event_card_id,
            "selected_player_id": target_player.id,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200, f"Failed: {response.text}"
    response_data = response.json()
    
    # Verify that 2 cards were discarded
    assert "discarded_cards" in response_data
    discarded_cards = response_data["discarded_cards"]
    amount = len(discarded_cards)
    assert amount == 2

    # Verify cards are now in DISCARD pile
    for card_id in not_so_fast_ids:
        card_in_db = db_session.get(Card, card_id)
        assert card_in_db is not None
        assert card_in_db.ubication == "DISCARD"

    # Verify websocket notification was called
    mock_notify.assert_called_once_with(
        game_id,
        current_player.id,
        current_player.name,
        target_player.id,
        target_player.name,
        amount,
    )


@patch("app.card.endpoints.websocket_manager.notify_discard_not_so_fast", new_callable=AsyncMock)
def test_discard_not_so_fast_target_has_no_cards(
    mock_notify: AsyncMock,
    client: TestClient,
    full_game_in_db: Game,
    db_session: Session,
):
    """Test when target player has no 'Not so fast...' cards to discard."""
    game_id = full_game_in_db.id
    
    # Re-query the game to attach it to the current session
    game = db_session.query(Game).filter(Game.id == game_id).first()
    current_player = next((p for p in game.player if p.is_host), None)
    target_player = next((p for p in game.player if not p.is_host), None)

    # Set current turn
    game.current_turn = current_player.id
    db_session.commit()

    # Create event card
    event_card_id = setup_event_card(db_session, current_player)

    # Target player has no "Not so fast..." cards
    # Give them some other cards
    setup_cards_in_hand(db_session, target_player, "Tommy Beresford", 2, "DETECTIVE")

    token = jwt.encode(
        {"sub": str(current_player.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    response = client.post(
        "/card/event/discard-not-so-fast",
        json={
            "event_card_id": event_card_id,
            "selected_player_id": target_player.id,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200, f"Failed: {response.text}"
    response_data = response.json()
    
    # Should return empty list since target has no "Not so fast..." cards
    assert "discarded_cards" in response_data
    assert len(response_data["discarded_cards"]) == 0


@patch("app.card.endpoints.websocket_manager.notify_discard_not_so_fast", new_callable=AsyncMock)
def test_discard_not_so_fast_not_your_turn(
    mock_notify: AsyncMock,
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

    # Create event card for current player (who is NOT in turn)
    event_card_id = setup_event_card(db_session, current_player)

    # Give other_player some "Not so fast..." cards
    setup_cards_in_hand(db_session, other_player, "Not so fast...", 1, "INSTANT")

    token = jwt.encode(
        {"sub": str(current_player.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    response = client.post(
        "/card/event/discard-not-so-fast",
        json={
            "event_card_id": event_card_id,
            "selected_player_id": other_player.id,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403
    assert "Not your turn" in response.json()["detail"]


def test_discard_not_so_fast_game_not_found(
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
        "/card/event/discard-not-so-fast",
        json={
            "event_card_id": 1,
            "selected_player_id": 2,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 404
    assert "Game not found" in response.json()["detail"]


@patch("app.card.endpoints.websocket_manager.notify_discard_not_so_fast", new_callable=AsyncMock)
def test_discard_not_so_fast_player_not_in_game(
    mock_notify: AsyncMock,
    client: TestClient,
    full_game_in_db: Game,
    db_session: Session,
):
    """Test error when player is not in the game."""
    game_id = full_game_in_db.id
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
        "/card/event/discard-not-so-fast",
        json={
            "event_card_id": event_card_id,
            "selected_player_id": valid_player.id,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403
    assert "Player not in this game" in response.json()["detail"]


@patch("app.card.endpoints.websocket_manager.notify_discard_not_so_fast", new_callable=AsyncMock)
def test_discard_not_so_fast_event_card_not_found(
    mock_notify: AsyncMock,
    client: TestClient,
    full_game_in_db: Game,
    db_session: Session,
):
    """Test error when event card doesn't exist."""
    game_id = full_game_in_db.id
    
    # Re-query the game to attach it to the current session
    game = db_session.query(Game).filter(Game.id == game_id).first()
    current_player = next((p for p in game.player if p.is_host), None)
    target_player = next((p for p in game.player if not p.is_host), None)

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
        "/card/event/discard-not-so-fast",
        json={
            "event_card_id": invalid_event_card_id,
            "selected_player_id": target_player.id,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 404
    assert "Event card not found" in response.json()["detail"]


@patch("app.card.endpoints.websocket_manager.notify_discard_not_so_fast", new_callable=AsyncMock)
def test_discard_not_so_fast_selected_player_not_found(
    mock_notify: AsyncMock,
    client: TestClient,
    full_game_in_db: Game,
    db_session: Session,
):
    """Test error when selected player doesn't exist in the game."""
    game_id = full_game_in_db.id
    
    # Re-query the game to attach it to the current session
    game = db_session.query(Game).filter(Game.id == game_id).first()
    current_player = next((p for p in game.player if p.is_host), None)

    # Set current turn
    game.current_turn = current_player.id
    db_session.commit()

    # Create event card
    event_card_id = setup_event_card(db_session, current_player)

    invalid_selected_player_id = 99999

    token = jwt.encode(
        {"sub": str(current_player.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    response = client.post(
        "/card/event/discard-not-so-fast",
        json={
            "event_card_id": event_card_id,
            "selected_player_id": invalid_selected_player_id,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 404
    assert "Selected player not found" in response.json()["detail"]


def test_discard_not_so_fast_invalid_token(
    client: TestClient,
    full_game_in_db: Game,
):
    """Test error when token is invalid."""
    invalid_token = "invalid.token.here"

    response = client.post(
        "/card/event/discard-not-so-fast",
        json={
            "event_card_id": 1,
            "selected_player_id": 2,
        },
        headers={"Authorization": f"Bearer {invalid_token}"},
    )

    assert response.status_code == 401
    assert "Invalid token" in response.json()["detail"]


@patch("app.card.endpoints.websocket_manager.notify_discard_not_so_fast", new_callable=AsyncMock)
def test_discard_not_so_fast_multiple_cards(
    mock_notify: AsyncMock,
    client: TestClient,
    full_game_in_db: Game,
    db_session: Session,
):
    """Test discarding multiple 'Not so fast...' cards from target player."""
    game_id = full_game_in_db.id
    
    # Re-query the game to attach it to the current session
    game = db_session.query(Game).filter(Game.id == game_id).first()
    current_player = next((p for p in game.player if p.is_host), None)
    target_player = next((p for p in game.player if not p.is_host), None)

    # Set current turn
    game.current_turn = current_player.id
    db_session.commit()

    # Create event card
    event_card_id = setup_event_card(db_session, current_player)

    # Give target player 5 "Not so fast..." cards
    not_so_fast_ids = setup_cards_in_hand(
        db_session, target_player, "Not so fast...", 5, "EVENT"
    )

    token = jwt.encode(
        {"sub": str(current_player.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    response = client.post(
        "/card/event/discard-not-so-fast",
        json={
            "event_card_id": event_card_id,
            "selected_player_id": target_player.id,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    response_data = response.json()
    
    # Verify all 5 cards were discarded
    assert len(response_data["discarded_cards"]) == 5

    # Verify all cards are in DISCARD pile
    for card_id in not_so_fast_ids:
        card_in_db = db_session.get(Card, card_id)
        assert card_in_db.ubication == "DISCARD"


@patch("app.card.endpoints.websocket_manager.notify_discard_not_so_fast", new_callable=AsyncMock)
def test_discard_not_so_fast_only_discards_not_so_fast_cards(
    mock_notify: AsyncMock,
    client: TestClient,
    full_game_in_db: Game,
    db_session: Session,
):
    """Test that only 'Not so fast...' cards are discarded, not other cards."""
    game_id = full_game_in_db.id
    
    # Re-query the game to attach it to the current session
    game = db_session.query(Game).filter(Game.id == game_id).first()
    current_player = next((p for p in game.player if p.is_host), None)
    target_player = next((p for p in game.player if not p.is_host), None)

    # Set current turn
    game.current_turn = current_player.id
    db_session.commit()

    # Create event card
    event_card_id = setup_event_card(db_session, current_player)

    # Give target player mixed cards: 2 "Not so fast..." and 3 other cards
    not_so_fast_ids = setup_cards_in_hand(
        db_session, target_player, "Not so fast...", 2, "EVENT"
    )
    other_card_ids = setup_cards_in_hand(
        db_session, target_player, "Tommy Beresford", 3, "DETECTIVE"
    )

    token = jwt.encode(
        {"sub": str(current_player.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    response = client.post(
        "/card/event/discard-not-so-fast",
        json={
            "event_card_id": event_card_id,
            "selected_player_id": target_player.id,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    response_data = response.json()
    
    # Only 2 "Not so fast..." cards should be discarded
    assert len(response_data["discarded_cards"]) == 2

    # Verify "Not so fast..." cards are in DISCARD
    for card_id in not_so_fast_ids:
        card_in_db = db_session.get(Card, card_id)
        assert card_in_db.ubication == "DISCARD"

    # Verify other cards remain in HAND
    for card_id in other_card_ids:
        card_in_db = db_session.get(Card, card_id)
        assert card_in_db.ubication == "HAND"
