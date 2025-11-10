"""Tests for social disgrace functionality - FIXED VERSION."""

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


def setup_secret_cards(
    db: Session,
    player: Player,
    visible: bool = False,
) -> list[int]:
    """Create 3 secret cards for the player."""
    card_ids = []
    card_names = ["SECRET 1", "SECRET 2", "SECRET 3"]
    
    for i, name in enumerate(card_names):
        secret_card = Card(
            game_id=player.game_id,
            player_id=player.id,
            name=name,
            type="SECRET",
            ubication="SECRET",
            is_visible=visible,
            hand_secret_order=i,
        )
        db.add(secret_card)
        db.flush()
        card_ids.append(secret_card.id)

    db.commit()
    return card_ids


def setup_event_card(
    db: Session,
    player: Player,
    card_name: str = "Another Victim"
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


def setup_cards_in_hand(
    db: Session,
    player: Player,
    card_name: str,
    count: int,
    card_type: str = "DETECTIVE",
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


# ==============================================================================
#  TESTS FOR ENTERING SOCIAL DISGRACE STATE
# ==============================================================================


@patch("app.card.endpoints.websocket_manager.notify_reveal_secret", new_callable=AsyncMock)
@patch("app.card.endpoints.websocket_manager.notify_fallen_disgrace_social", new_callable=AsyncMock)
def test_player_enters_social_disgrace_when_all_secrets_revealed(
    mock_notify_disgrace: AsyncMock,
    mock_notify_reveal: AsyncMock,
    client: TestClient,
    in_progress_game_in_db: Game,
    db_session: Session,
):
    """Test that a player enters social disgrace when all 3 secret cards are revealed."""
    game_id = in_progress_game_in_db.id
    
    # Re-query the game to attach it to the current session
    game = db_session.query(Game).filter(Game.id == game_id).first()
    revealer = next((p for p in game.player if p.is_host), None)
    target = next((p for p in game.player if not p.is_host), None)

    # Set current turn to revealer
    game.current_turn = revealer.id
    db_session.commit()

    # Create 3 secret cards for target player (all hidden initially)
    secret_card_ids = setup_secret_cards(db_session, target, visible=False)

    token = jwt.encode(
        {"sub": str(revealer.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    # Reveal first two cards - should NOT trigger disgrace
    for i in range(2):
        response = client.post(
            "/card/event/reveal-secret",
            json={
                "target_player_id": target.id,
                "card_index": i,
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200

    # Re-query target from database to get fresh state
    target = db_session.query(Player).filter(Player.id == target.id).first()
    assert target.is_disgrace_social == False

    # Reveal the third card - should trigger disgrace
    response = client.post(
        "/card/event/reveal-secret",
        json={
            "target_player_id": target.id,
            "card_index": 2,
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    
    assert response.status_code == 200

    # Re-query target again to verify disgrace state
    target = db_session.query(Player).filter(Player.id == target.id).first()
    assert target.is_disgrace_social == True

    # Verify websocket notification was called for social disgrace
    mock_notify_disgrace.assert_called_once()
    call_args = mock_notify_disgrace.call_args
    assert call_args[1]["game_id"] == game_id
    assert call_args[1]["player_id"] == target.id


@patch("app.card.endpoints.websocket_manager.notify_reveal_secret", new_callable=AsyncMock)
def test_player_not_in_disgrace_with_two_revealed_secrets(
    mock_notify_reveal: AsyncMock,
    client: TestClient,
    in_progress_game_in_db: Game,
    db_session: Session,
):
    """Test that a player is NOT in disgrace with only 2 secrets revealed."""
    game_id = in_progress_game_in_db.id
    
    game = db_session.query(Game).filter(Game.id == game_id).first()
    revealer = next((p for p in game.player if p.is_host), None)
    target = next((p for p in game.player if not p.is_host), None)

    game.current_turn = revealer.id
    db_session.commit()

    # Create 3 secret cards
    secret_card_ids = setup_secret_cards(db_session, target, visible=False)

    token = jwt.encode(
        {"sub": str(revealer.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    # Reveal only 2 cards
    for i in range(2):
        response = client.post(
            "/card/event/reveal-secret",
            json={
                "target_player_id": target.id,
                "card_index": i,
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200

    # Re-query target to verify NOT in disgrace
    target = db_session.query(Player).filter(Player.id == target.id).first()
    assert target.is_disgrace_social == False


# ==============================================================================
#  TESTS FOR LEAVING SOCIAL DISGRACE STATE
# ==============================================================================


@patch("app.card.endpoints.websocket_manager.notify_hide_secret", new_callable=AsyncMock)
@patch("app.card.endpoints.websocket_manager.notify_left_disgrace_social", new_callable=AsyncMock)
def test_player_leaves_social_disgrace_when_secret_hidden(
    mock_notify_left: AsyncMock,
    mock_notify_hide: AsyncMock,
    client: TestClient,
    in_progress_game_in_db: Game,
    db_session: Session,
):
    """Test that a player leaves social disgrace when a secret card is hidden."""
    game_id = in_progress_game_in_db.id
    
    game = db_session.query(Game).filter(Game.id == game_id).first()
    player = next((p for p in game.player if p.is_host), None)
    target = next((p for p in game.player if not p.is_host), None)

    game.current_turn = player.id
    db_session.commit()

    # Create 3 secret cards for target player (all visible = in disgrace)
    secret_card_ids = setup_secret_cards(db_session, target, visible=True)
    
    # Manually set player in disgrace state
    target.is_disgrace_social = True
    db_session.commit()

    # Verify player is in disgrace
    target = db_session.query(Player).filter(Player.id == target.id).first()
    assert target.is_disgrace_social == True

    token = jwt.encode(
        {"sub": str(player.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    # Hide one secret card
    response = client.post(
        "/card/event/hide-secret",
        json={
            "target_player_id": target.id,
            "card_index": 0,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200

    # Re-query target to verify LEFT disgrace
    target = db_session.query(Player).filter(Player.id == target.id).first()
    assert target.is_disgrace_social == False

    # Verify websocket notification was called
    mock_notify_left.assert_called_once()
    call_args = mock_notify_left.call_args
    assert call_args[1]["game_id"] == game_id
    assert call_args[1]["player_id"] == target.id


@patch("app.card.endpoints.websocket_manager.notify_hide_secret", new_callable=AsyncMock)
@patch("app.card.endpoints.websocket_manager.notify_left_disgrace_social", new_callable=AsyncMock)
def test_player_leaves_disgrace_when_one_secret_hidden_from_four(
    mock_notify_left: AsyncMock,
    mock_notify_hide: AsyncMock,
    client: TestClient,
    in_progress_game_in_db: Game,
    db_session: Session,
):
    """Test that hiding one secret removes disgrace even with 4 secret cards (edge case).
    
    Rule: Player is in disgrace if and only if ALL secret cards are visible.
    So if a player has 4 secrets all visible and one is hidden, they leave disgrace.
    """
    game_id = in_progress_game_in_db.id
    
    game = db_session.query(Game).filter(Game.id == game_id).first()
    player = next((p for p in game.player if p.is_host), None)
    target = next((p for p in game.player if not p.is_host), None)

    game.current_turn = player.id
    db_session.commit()

    # Create 4 secret cards (edge case with more than 3), all visible
    for i in range(4):
        secret_card = Card(
            game_id=target.game_id,
            player_id=target.id,
            name=f"SECRET {i}",
            type="SECRET",
            ubication="SECRET",
            is_visible=True,
            hand_secret_order=i,
        )
        db_session.add(secret_card)
    db_session.commit()
    
    # Player is in disgrace because all 4 secrets are visible
    target.is_disgrace_social = True
    db_session.commit()

    token = jwt.encode(
        {"sub": str(player.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    # Hide one secret - now not all are visible, so should leave disgrace
    response = client.post(
        "/card/event/hide-secret",
        json={
            "target_player_id": target.id,
            "card_index": 0,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200

    # Re-query target - should have LEFT disgrace (not all secrets visible anymore)
    target = db_session.query(Player).filter(Player.id == target.id).first()
    assert target.is_disgrace_social == False
    
    # Verify websocket notification was called
    mock_notify_left.assert_called_once()
    call_args = mock_notify_left.call_args
    assert call_args[1]["game_id"] == game_id
    assert call_args[1]["player_id"] == target.id


# ==============================================================================
#  TESTS FOR RESTRICTIONS WHEN IN SOCIAL DISGRACE
# ==============================================================================


def test_player_in_disgrace_cannot_play_event_card(
    client: TestClient,
    in_progress_game_in_db: Game,
    db_session: Session,
):
    """Test that a player in social disgrace cannot play event cards."""
    game_id = in_progress_game_in_db.id
    
    game = db_session.query(Game).filter(Game.id == game_id).first()
    player_in_disgrace = next((p for p in game.player if p.is_host), None)
    other_player = next((p for p in game.player if not p.is_host), None)

    game.current_turn = player_in_disgrace.id
    db_session.commit()

    # Setup: Put player in disgrace
    secret_card_ids = setup_secret_cards(db_session, player_in_disgrace, visible=True)
    player_in_disgrace.is_disgrace_social = True
    db_session.commit()

    # Give player an event card
    event_card_id = setup_event_card(db_session, player_in_disgrace, "Another Victim")

    # Create a set for other player to steal
    set_cards = setup_cards_in_hand(db_session, other_player, "Miss Marple", 3, "DETECTIVE")
    for card_id in set_cards:
        card = db_session.get(Card, card_id)
        card.ubication = "SET"
        card.set_id = 1
    db_session.commit()

    token = jwt.encode(
        {"sub": str(player_in_disgrace.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    # Try to play the event card (steal set)
    response = client.post(
        "/card/event/steal-set",
        json={
            "card_event_id": event_card_id,
            "cards_id": set_cards,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    # Should be forbidden
    assert response.status_code == 403
    assert "social disgrace" in response.json()["detail"].lower()


def test_player_in_disgrace_cannot_play_discard_not_so_fast(
    client: TestClient,
    in_progress_game_in_db: Game,
    db_session: Session,
):
    """Test that a player in disgrace cannot use discard-not-so-fast event."""
    game_id = in_progress_game_in_db.id
    
    game = db_session.query(Game).filter(Game.id == game_id).first()
    player_in_disgrace = next((p for p in game.player if p.is_host), None)
    target_player = next((p for p in game.player if not p.is_host), None)

    game.current_turn = player_in_disgrace.id
    db_session.commit()

    # Put player in disgrace
    secret_card_ids = setup_secret_cards(db_session, player_in_disgrace, visible=True)
    player_in_disgrace.is_disgrace_social = True
    db_session.commit()

    # Create event card
    event_card_id = setup_event_card(db_session, player_in_disgrace, "Mirada Penetrante")

    # Give target some "Not so fast..." cards
    setup_cards_in_hand(db_session, target_player, "Not so fast...", 2, "INSTANT")

    token = jwt.encode(
        {"sub": str(player_in_disgrace.id), "game_id": game_id},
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

    assert response.status_code == 403
    assert "social disgrace" in response.json()["detail"].lower()


def test_player_in_disgrace_cannot_play_delay_escape(
    client: TestClient,
    in_progress_game_in_db: Game,
    db_session: Session,
):
    """Test that a player in disgrace cannot use delay-escape event."""
    game_id = in_progress_game_in_db.id
    
    game = db_session.query(Game).filter(Game.id == game_id).first()
    player_in_disgrace = next((p for p in game.player if p.is_host), None)

    game.current_turn = player_in_disgrace.id
    db_session.commit()

    # Put player in disgrace
    secret_card_ids = setup_secret_cards(db_session, player_in_disgrace, visible=True)
    player_in_disgrace.is_disgrace_social = True
    db_session.commit()

    # Create event card
    event_card_id = setup_event_card(
        db_session, player_in_disgrace, "Delay the murderer's escape!"
    )

    token = jwt.encode(
        {"sub": str(player_in_disgrace.id), "game_id": game_id},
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
    assert "social disgrace" in response.json()["detail"].lower()


def test_player_in_disgrace_cannot_take_from_discard(
    client: TestClient,
    in_progress_game_in_db: Game,
    db_session: Session,
):
    """Test that a player in disgrace cannot take cards from discard pile (look-into-ashes with selection)."""
    game_id = in_progress_game_in_db.id
    
    game = db_session.query(Game).filter(Game.id == game_id).first()
    player_in_disgrace = next((p for p in game.player if p.is_host), None)

    game.current_turn = player_in_disgrace.id
    db_session.commit()

    # Put player in disgrace
    secret_card_ids = setup_secret_cards(db_session, player_in_disgrace, visible=True)
    player_in_disgrace.is_disgrace_social = True
    db_session.commit()

    # Create event card and discard card
    event_card_id = setup_event_card(db_session, player_in_disgrace, "Look into the ashes")
    
    discard_card = Card(
        game_id=game_id,
        player_id=None,
        name="Tommy Beresford",
        type="DETECTIVE",
        ubication="DISCARD",
        is_visible=True,
        discard_order=1,
    )
    db_session.add(discard_card)
    db_session.commit()

    token = jwt.encode(
        {"sub": str(player_in_disgrace.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    response = client.post(
        "/card/event/last-five-discard",
        json={
            "card_event_id": event_card_id,
            "selected_card_id": discard_card.id,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403
    assert "social disgrace" in response.json()["detail"].lower()


# ==============================================================================
#  TESTS FOR ALLOWED ACTIONS IN SOCIAL DISGRACE
# ==============================================================================


def test_player_in_disgrace_can_draw_cards(
    client: TestClient,
    in_progress_game_in_db: Game,
    db_session: Session,
):
    """Test that a player in disgrace CAN still draw cards from deck."""
    game_id = in_progress_game_in_db.id
    
    game = db_session.query(Game).filter(Game.id == game_id).first()
    player_in_disgrace = next((p for p in game.player if p.is_host), None)

    game.current_turn = player_in_disgrace.id
    db_session.commit()

    # Put player in disgrace
    secret_card_ids = setup_secret_cards(db_session, player_in_disgrace, visible=True)
    player_in_disgrace.is_disgrace_social = True
    db_session.commit()

    # Create cards in deck
    for i in range(5):
        deck_card = Card(
            game_id=game_id,
            player_id=None,
            name="Tommy Beresford",
            type="DETECTIVE",
            ubication="DECK",
            is_visible=False,
        )
        db_session.add(deck_card)
    db_session.commit()

    token = jwt.encode(
        {"sub": str(player_in_disgrace.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    response = client.post(
        "/card/add",
        json={"count": 2},
        headers={"Authorization": f"Bearer {token}"},
    )

    # Should be allowed
    assert response.status_code == 200
    response_data = response.json()
    assert "cards" in response_data


def test_player_in_disgrace_can_discard_cards(
    client: TestClient,
    in_progress_game_in_db: Game,
    db_session: Session,
):
    """Test that a player in disgrace CAN still discard cards."""
    game_id = in_progress_game_in_db.id
    
    game = db_session.query(Game).filter(Game.id == game_id).first()
    player_in_disgrace = next((p for p in game.player if p.is_host), None)

    game.current_turn = player_in_disgrace.id
    db_session.commit()

    # Put player in disgrace
    secret_card_ids = setup_secret_cards(db_session, player_in_disgrace, visible=True)
    player_in_disgrace.is_disgrace_social = True
    db_session.commit()

    # Give player cards to discard
    cards_to_discard = setup_cards_in_hand(
        db_session, player_in_disgrace, "Tommy Beresford", 3, "DETECTIVE"
    )

    token = jwt.encode(
        {"sub": str(player_in_disgrace.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    response = client.post(
        "/card/discard",
        json={"cards_id": cards_to_discard},
        headers={"Authorization": f"Bearer {token}"},
    )

    # Should be allowed
    assert response.status_code == 200
    response_data = response.json()
    assert "discarded_cards" in response_data
    assert len(response_data["discarded_cards"]) == 3


# ==============================================================================
#  TESTS FOR EDGE CASES
# ==============================================================================


@patch("app.card.endpoints.websocket_manager.notify_reveal_secret", new_callable=AsyncMock)
@patch("app.card.endpoints.websocket_manager.notify_fallen_disgrace_social", new_callable=AsyncMock)
def test_disgrace_only_triggers_on_third_secret_reveal(
    mock_notify_disgrace: AsyncMock,
    mock_notify_reveal: AsyncMock,
    client: TestClient,
    in_progress_game_in_db: Game,
    db_session: Session,
):
    """Test that disgrace notification only happens when the last secret is revealed."""
    game_id = in_progress_game_in_db.id
    
    game = db_session.query(Game).filter(Game.id == game_id).first()
    revealer = next((p for p in game.player if p.is_host), None)
    target = next((p for p in game.player if not p.is_host), None)

    game.current_turn = revealer.id
    db_session.commit()

    secret_card_ids = setup_secret_cards(db_session, target, visible=False)

    token = jwt.encode(
        {"sub": str(revealer.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    # Reveal first card
    client.post(
        "/card/event/reveal-secret",
        json={"target_player_id": target.id, "card_index": 0},
        headers={"Authorization": f"Bearer {token}"},
    )
    
    # Disgrace notification should NOT have been called yet
    mock_notify_disgrace.assert_not_called()

    # Reveal second card
    client.post(
        "/card/event/reveal-secret",
        json={"target_player_id": target.id, "card_index": 1},
        headers={"Authorization": f"Bearer {token}"},
    )
    
    # Still should NOT have been called
    mock_notify_disgrace.assert_not_called()

    # Reveal third card
    client.post(
        "/card/event/reveal-secret",
        json={"target_player_id": target.id, "card_index": 2},
        headers={"Authorization": f"Bearer {token}"},
    )
    
    # NOW it should have been called
    mock_notify_disgrace.assert_called_once()


@patch("app.card.endpoints.websocket_manager.notify_hide_secret", new_callable=AsyncMock)
@patch("app.card.endpoints.websocket_manager.notify_left_disgrace_social", new_callable=AsyncMock)
def test_leaving_disgrace_only_triggers_when_hiding_one_secret(
    mock_notify_left: AsyncMock,
    mock_notify_hide: AsyncMock,
    client: TestClient,
    in_progress_game_in_db: Game,
    db_session: Session,
):
    """Test that leaving disgrace notification only happens once."""
    game_id = in_progress_game_in_db.id
    
    game = db_session.query(Game).filter(Game.id == game_id).first()
    player = next((p for p in game.player if p.is_host), None)
    target = next((p for p in game.player if not p.is_host), None)

    game.current_turn = player.id
    db_session.commit()

    # All 3 secrets visible, player in disgrace
    secret_card_ids = setup_secret_cards(db_session, target, visible=True)
    target.is_disgrace_social = True
    db_session.commit()

    token = jwt.encode(
        {"sub": str(player.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    # Hide first card - should trigger leaving disgrace
    client.post(
        "/card/event/hide-secret",
        json={"target_player_id": target.id, "card_index": 0},
        headers={"Authorization": f"Bearer {token}"},
    )
    
    # Should have been called once
    assert mock_notify_left.call_count == 1

    # Hide second card - should NOT trigger again (already out of disgrace)
    client.post(
        "/card/event/hide-secret",
        json={"target_player_id": target.id, "card_index": 1},
        headers={"Authorization": f"Bearer {token}"},
    )
    
    # Still should be called only once
    assert mock_notify_left.call_count == 1


def test_player_not_in_disgrace_can_play_events_normally(
    client: TestClient,
    in_progress_game_in_db: Game,
    db_session: Session,
):
    """Test that a player NOT in disgrace can play events normally."""
    game_id = in_progress_game_in_db.id
    
    game = db_session.query(Game).filter(Game.id == game_id).first()
    player = next((p for p in game.player if p.is_host), None)
    other_player = next((p for p in game.player if not p.is_host), None)

    game.current_turn = player.id
    db_session.commit()

    # Player has secret cards but NOT all revealed (not in disgrace)
    secret_card_ids = setup_secret_cards(db_session, player, visible=False)
    # Reveal only 2
    for i in range(2):
        card = db_session.get(Card, secret_card_ids[i])
        card.is_visible = True
    db_session.commit()

    # Verify NOT in disgrace
    player = db_session.query(Player).filter(Player.id == player.id).first()
    assert player.is_disgrace_social == False

    # Give player an event card
    event_card_id = setup_event_card(db_session, player, "Another Victim")

    # Create a set for other player to steal
    set_cards = setup_cards_in_hand(db_session, other_player, "Miss Marple", 3, "DETECTIVE")
    for card_id in set_cards:
        card = db_session.get(Card, card_id)
        card.ubication = "SET"
        card.set_id = 1
    db_session.commit()

    token = jwt.encode(
        {"sub": str(player.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    # Should be able to play the event
    response = client.post(
        "/card/event/steal-set",
        json={
            "card_event_id": event_card_id,
            "cards_id": set_cards,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    # Should succeed
    assert response.status_code == 200
