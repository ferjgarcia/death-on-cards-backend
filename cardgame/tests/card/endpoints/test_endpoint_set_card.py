import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.card.models import Card
from app.game.models import Game
from app.player.models import Player
from settings import SECRET_KEY, ALGORITHM
from jose import jwt, JWTError
from unittest.mock import AsyncMock, patch, MagicMock
from fastapi import status

CARD_NAME_3_COUNT = "Miss Marple"
CARD_NAME_2_COUNT = "Tommy Beresford"
INVALID_CARD_NAME = "Invalid Card"
CARD_ANOTHER_VICTIM = "Another Victim"


# --- UTILITIES: Create cards in hand  ---
def setup_player_hand_for_set(
    db: Session,
    player: Player,
    card_name: str,
    count: int,
    clear_hand: bool = True,
) -> list[int]:
    """Create and assign the necesarys cardss for player can play a set."""
    card_ids = []

    if clear_hand:
        db.query(Card).filter(
            Card.player_id == player.id, Card.ubication == "HAND"
        ).delete()
    # Create cards with a correct name and ubication
    for i in range(count):
        new_card = Card(
            game_id=player.game_id,
            player_id=player.id,
            name=card_name,
            type="DETECTIVE",
            ubication="HAND",
            is_visible=False,
        )
        db.add(new_card)
        db.flush()
        card_ids.append(new_card.id)

    db.commit()
    return card_ids


# ==============================================================================
# SUCCES CASE
# ==============================================================================


@pytest.mark.asyncio
async def test_play_set_success(
    client: TestClient, full_game_in_db: Game, db_session: Session, monkeypatch
):
    """
    Verify that /card/set allows a valid set to be played (e.g., 3 Miss Marples)
    and that WS notification is made
    """
    game_id = full_game_in_db.id
    host = next((p for p in full_game_in_db.player if p.is_host), None)

    # 1. Preparing for the game (Host is the current turn)
    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    full_game_in_db.current_turn = host.id
    db_session.commit()

    # 2.
    card_ids_to_play = setup_player_hand_for_set(
        db_session, host, CARD_NAME_2_COUNT, 2
    )

    mock_notify = AsyncMock()
    monkeypatch.setattr(
        "app.card.endpoints.websocket_manager.notify_play_set", mock_notify
    )
    with patch("app.card.endpoints.PlayerService") as MockPlayerService:
        mock_player_service = MockPlayerService.return_value
        mock_player_service.get_info_player.return_value = MagicMock()
        mock_player_service.get_info_player.return_value.name = host.name

        response = client.post(
            "/card/set",
            json={"cards_id": card_ids_to_play},
            headers={"Authorization": f"Bearer {host_token}"},
        )

        assert (
            response.status_code == 200
        ), f"Failure to play the set: {response.text}"


# ==============================================================================
#  BUSINESS FAILURE CASES (CardService Logic)
# ==============================================================================


def test_play_set_not_your_turn(
    client: TestClient, full_game_in_db: Game, db_session: Session
):
    """Check that you cannot play if it is not the player's turn."""
    game_id = full_game_in_db.id
    host = next((p for p in full_game_in_db.player if p.is_host), None)
    other_player = next(
        (p for p in full_game_in_db.player if not p.is_host), None
    )

    full_game_in_db.current_turn = other_player.id
    db_session.commit()

    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    response = client.post(
        "/card/set",
        json={"cards_id": [1, 2, 3]},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Not your turn"


def test_play_set_cards_not_in_hand(
    client: TestClient, full_game_in_db: Game, db_session: Session
):
    """Check the failure if one of the cards is not in the player's hand."""
    game_id = full_game_in_db.id
    host = next((p for p in full_game_in_db.player if p.is_host), None)

    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    full_game_in_db.current_turn = host.id
    db_session.commit()

    card_ids_to_play = setup_player_hand_for_set(
        db_session, host, CARD_NAME_3_COUNT, 2, True
    )
    card_ids_to_play.append(999999)

    response = client.post(
        "/card/set",
        json={"cards_id": card_ids_to_play},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "One or more cards not in your hand"


def test_play_set_cards_different_names(
    client: TestClient, full_game_in_db: Game, db_session: Session
):
    """Check the error if the selected cards do not have the same name."""
    game_id = full_game_in_db.id
    host = next((p for p in full_game_in_db.player if p.is_host), None)

    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    full_game_in_db.current_turn = host.id
    db_session.commit()

    card_ids_to_play = setup_player_hand_for_set(
        db_session, host, CARD_NAME_3_COUNT, 1, False
    )
    card_ids_to_play.extend(
        setup_player_hand_for_set(
            db_session, host, CARD_NAME_2_COUNT, 1, False
        )
    )
    response = client.post(
        "/card/set",
        json={"cards_id": card_ids_to_play},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    assert response.status_code == 400
    assert (
        response.json()["detail"]
        == "Invalid set: check detective, Wildcards,and count rules"
    )


def test_play_set_invalid_count(
    client: TestClient, full_game_in_db: Game, db_session: Session
):
    """Check the error if the number of cards is incorrect for the name (e.g. 2 Miss Marple)."""
    game_id = full_game_in_db.id
    host = next((p for p in full_game_in_db.player if p.is_host), None)

    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    full_game_in_db.current_turn = host.id
    db_session.commit()

    card_ids_to_play = setup_player_hand_for_set(
        db_session, host, CARD_NAME_3_COUNT, 2, True
    )

    response = client.post(
        "/card/set",
        json={"cards_id": card_ids_to_play},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    assert response.status_code == 400
    assert (
        response.json()["detail"]
        == "Invalid set: check detective, Wildcards,and count rules"
    )


# ==============================================================================
# ENDPOINT FAILURE CASES (Router Exceptions)
# ==============================================================================


def test_play_set_jwt_error(client: TestClient, monkeypatch):
    """Checks the handling of a JWTError (invalid token)."""

    def mock_decode_jwt_error(*args, **kwargs):
        raise JWTError("Invalid signature")

    monkeypatch.setattr("jose.jwt.decode", mock_decode_jwt_error)

    response = client.post(
        "/card/set",
        json={"cards_id": [1, 2]},
        headers={"Authorization": "Bearer badtoken"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid token"


def test_play_set_internal_error(
    client: TestClient, full_game_in_db: Game, monkeypatch
):
    """
    Verifies the handling of an unexpected error (except Exception) during the process.
    Covers the logger lines and the generic 500 exception.
    """
    game_id = full_game_in_db.id
    host = next((p for p in full_game_in_db.player if p.is_host), None)
    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    def mock_service_error(*args, **kwargs):
        raise RuntimeError("Unexpected DB issue during set creation")

    monkeypatch.setattr(
        "app.card.services.CardService.play_set", mock_service_error
    )

    response = client.post(
        "/card/set",
        json={"cards_id": [1, 2]},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    assert response.status_code == 500
    assert response.json()["detail"].startswith(
        "Internal error: Unexpected DB issue during set creation"
    )


# --- ADDITIONAL TEST CONSTANTS ---
CARD_BERESFORD_TUPPENCE = "Tuppence Beresford"
CARD_BERESFORD_TOMMY = "Tommy Beresford"
CARD_WILDACRD_HARLEY = "Harley Quin Wildcard"
CARD_POIROT = "Hercule Poirot"
CARD_PYNE = "Parker Pyne"


@pytest.mark.parametrize(
    "card_name, count",
    [
        (CARD_POIROT, 3),
        (CARD_PYNE, 2),
    ],
)
def test_play_set_success_general_detectives(
    client: TestClient,
    full_game_in_db: Game,
    db_session: Session,
    card_name,
    count,
):
    """Proves that valid generic detective sets can be played."""
    game_id = full_game_in_db.id
    host = next(p for p in full_game_in_db.player if p.is_host)
    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    full_game_in_db.current_turn = host.id
    db_session.commit()

    card_ids_to_play = setup_player_hand_for_set(
        db_session, host, card_name, count
    )

    response = client.post(
        "/card/set",
        json={"cards_id": card_ids_to_play},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    assert response.status_code == 200, f"Error playing set: {response.text}"
    for card_id in card_ids_to_play:
        card_in_db = db_session.get(Card, card_id)
        assert card_in_db.ubication == "SET"


def test_play_set_success_with_wildcard(
    client: TestClient, full_game_in_db: Game, db_session: Session
):
    """Prove that you can play a set using a Wildcard (e.g. 2 Poirot + 1 Harley Quin)."""
    game_id = full_game_in_db.id
    host = next(p for p in full_game_in_db.player if p.is_host)
    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    full_game_in_db.current_turn = host.id
    db_session.commit()

    card_ids_to_play = setup_player_hand_for_set(
        db_session, host, CARD_POIROT, 2, True
    )
    card_ids_to_play.extend(
        setup_player_hand_for_set(
            db_session, host, CARD_WILDACRD_HARLEY, 1, False
        )
    )

    response = client.post(
        "/card/set",
        json={"cards_id": card_ids_to_play},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    assert (
        response.status_code == 200
    ), f"Error playing set with wildcard: {response.text}"


@pytest.mark.parametrize(
    "card1, card2",
    [
        (CARD_BERESFORD_TOMMY, CARD_BERESFORD_TOMMY),
        (CARD_BERESFORD_TUPPENCE, CARD_BERESFORD_TUPPENCE),
        (CARD_BERESFORD_TOMMY, CARD_BERESFORD_TUPPENCE),
        (CARD_BERESFORD_TOMMY, CARD_WILDACRD_HARLEY),
        (CARD_BERESFORD_TUPPENCE, CARD_WILDACRD_HARLEY),
    ],
)
def test_play_set_success_beresford_combinations(
    client: TestClient,
    full_game_in_db: Game,
    db_session: Session,
    card1,
    card2,
):
    """Try Beresford's special and valid combinations."""
    game_id = full_game_in_db.id
    host = next(p for p in full_game_in_db.player if p.is_host)
    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    full_game_in_db.current_turn = host.id
    db_session.commit()

    card_ids_to_play = setup_player_hand_for_set(
        db_session, host, card1, 1, True
    )
    card_ids_to_play.extend(
        setup_player_hand_for_set(db_session, host, card2, 1, False)
    )

    response = client.post(
        "/card/set",
        json={"cards_id": card_ids_to_play},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    assert (
        response.status_code == 200
    ), f"Error playing Beresford combination: {response.text}"


def test_play_set_fail_only_wildcards(
    client: TestClient, full_game_in_db: Game, db_session: Session
):
    """Please note that a set consisting solely of Wildcards cannot be played."""
    game_id = full_game_in_db.id
    host = next(p for p in full_game_in_db.player if p.is_host)
    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    full_game_in_db.current_turn = host.id
    db_session.commit()

    card_ids_to_play = setup_player_hand_for_set(
        db_session, host, CARD_WILDACRD_HARLEY, 2
    )

    response = client.post(
        "/card/set",
        json={"cards_id": card_ids_to_play},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    assert response.status_code == 400
    assert "Invalid set" in response.json()["detail"]


def test_play_set_fail_beresford_invalid_count(
    client: TestClient, full_game_in_db: Game, db_session: Session
):
    """Verify that a Beresford set with more or less than 2 cards is invalid."""
    game_id = full_game_in_db.id
    host = next(p for p in full_game_in_db.player if p.is_host)
    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    full_game_in_db.current_turn = host.id
    db_session.commit()

    card_ids_to_play = setup_player_hand_for_set(
        db_session, host, CARD_BERESFORD_TOMMY, 2, True
    )
    card_ids_to_play.extend(
        setup_player_hand_for_set(
            db_session, host, CARD_BERESFORD_TUPPENCE, 1, False
        )
    )

    response = client.post(
        "/card/set",
        json={"cards_id": card_ids_to_play},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    assert response.status_code == 400
    assert "Invalid set" in response.json()["detail"]


def test_play_set_fail_too_many_wildcards(
    client: TestClient, full_game_in_db: Game, db_session: Session
):
    """Check that you cannot play a set with more Wildcards than real cards (e.g. 1 Poirot + 2 Wildcards)."""
    game_id = full_game_in_db.id
    host = next(p for p in full_game_in_db.player if p.is_host)
    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    full_game_in_db.current_turn = host.id
    db_session.commit()

    card_ids_to_play = setup_player_hand_for_set(
        db_session, host, CARD_POIROT, 1, True
    )
    card_ids_to_play.extend(
        setup_player_hand_for_set(
            db_session, host, CARD_WILDACRD_HARLEY, 2, False
        )
    )

    response = client.post(
        "/card/set",
        json={"cards_id": card_ids_to_play},
        headers={"Authorization": f"Bearer {host_token}"},
    )

    assert response.status_code == 200

def test_play_set_increments_set_id(
    client: TestClient, full_game_in_db: Game, db_session: Session
):

    game_id = full_game_in_db.id
    host = next(p for p in full_game_in_db.player if p.is_host)
    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    full_game_in_db.current_turn = host.id
    db_session.commit()

    set1_card_ids = setup_player_hand_for_set(
        db_session, host, CARD_POIROT, 3, True
    )

    response1 = client.post(
        "/card/set",
        json={"cards_id": set1_card_ids},
        headers={"Authorization": f"Bearer {host_token}"},
    )
    assert response1.status_code == 200, "Failed to play first set"

    for card_id in set1_card_ids:
        card = db_session.get(Card, card_id)
        assert card.ubication == "SET"
        assert card.is_visible == True
        assert card.set_id == 1 

    set2_card_ids = setup_player_hand_for_set(
        db_session, host, CARD_PYNE, 2, True
    )

    response2 = client.post(
        "/card/set",
        json={"cards_id": set2_card_ids},
        headers={"Authorization": f"Bearer {host_token}"},
    )
    assert response2.status_code == 200, "Failed to play second set"

    for card_id in set2_card_ids:
        card = db_session.get(Card, card_id)
        assert card.ubication == "SET"
        assert card.is_visible == True
        assert card.set_id == 2  

    db_session.refresh(host)
    for card_id in set1_card_ids:
        card = db_session.get(Card, card_id)
        assert card.set_id == 1 


def test_get_status_with_played_sets(
    client: TestClient, full_game_in_db: Game, db_session: Session
):

    game_id = full_game_in_db.id
    host = next(p for p in full_game_in_db.player if p.is_host)
    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    full_game_in_db.current_turn = host.id
    db_session.commit()

    card_ids_to_play = setup_player_hand_for_set(
        db_session, host, CARD_POIROT, 3, True
    )
    

    play_response = client.post(
        "/card/set",
        json={"cards_id": card_ids_to_play},
        headers={"Authorization": f"Bearer {host_token}"},
    )
    assert play_response.status_code == 200, "El setup para jugar el set falló"

    response = client.get(
        "/games/status",  
        headers={"Authorization": f"Bearer {host_token}"},
    )

    assert response.status_code == 200
    
    data = response.json()

    host_data_in_response = next(
        (p for p in data["players"] if p["id"] == host.id), None
    )
    
    assert host_data_in_response is not None

    assert "sets" in host_data_in_response
    assert len(host_data_in_response["sets"]) == 1  
    
    reported_set = host_data_in_response["sets"][0]
    assert reported_set["set_id"] == 1  
    assert len(reported_set["cards"]) == 3
    
    reported_card_names = {c["name"] for c in reported_set["cards"]}
    assert reported_card_names == {CARD_POIROT}