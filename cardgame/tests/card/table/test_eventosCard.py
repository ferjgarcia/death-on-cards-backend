import pytest
from app.models.db import Base
from app.card.models import Card
from app.card.services import CardService
from unittest.mock import patch
from fastapi import HTTPException


def setup_event_test(db_session, full_game_in_db):
    """Utility function to configure the game, players, turns, and event cards."""
    game = full_game_in_db
    player = game.player[0]

    game.current_turn = player.id
    db_session.commit()

    db_session.query(Card).filter(Card.player_id == player.id).delete()

    event_card = Card(
        name="Look into the ashes",
        type="EVENT",
        game=game,
        player=player,
        ubication="HAND",
        is_visible=False,
    )
    db_session.add(event_card)

    discard_cards_names = [f"Discard {i}" for i in range(10)]

    for i, name in enumerate(discard_cards_names):
        discard_card = Card(
            name=name,
            type="NORMAL",
            game=game,
            ubication="DISCARD",
            is_visible=(i == 9),
        )
        db_session.add(discard_card)

    db_session.commit()
    db_session.refresh(event_card)

    return game, player, event_card


def test_look_into_the_ashes_success(db_session, full_game_in_db):
    """
    Check the success flow: reveal the top 5 cards from the discard pile
    and consume the event card.
    """
    # --- SETUP ---
    game, player, event_card = setup_event_test(db_session, full_game_in_db)
    service = CardService(db=db_session)

    mock_result = [{"name": f"Card {i}", "id": i} for i in range(5)]

    with patch.object(
        service, "get_last_five_discard", return_value=mock_result
    ) as mock_get_discards:

        # --- ACTION ---
        result = service.look_into_the_ashes_event(
            game_id=game.id, player_id=player.id, card_event_id=event_card.id
        )

        # --- ASSERTIONS ---

        assert (
            len(result) == 5
        ), "You must return exactly 5 cards from the discard pile."
        assert (
            result == mock_result
        ), "The result does not match the expected cards."

        mock_get_discards.assert_called_once_with(game.id)


def test_look_into_the_ashes_failure_not_your_turn(
    db_session, full_game_in_db
):
    "Verify that it fails if it is not the player's turn."
    game, player, event_card = setup_event_test(db_session, full_game_in_db)
    service = CardService(db=db_session)

    game.current_turn = game.player[1].id
    db_session.commit()

    with pytest.raises(HTTPException) as exc_info:
        service.look_into_the_ashes_event(
            game_id=game.id, player_id=player.id, card_event_id=event_card.id
        )

    assert exc_info.value.status_code == 403
    assert "Not your turn" in exc_info.value.detail


def test_look_into_the_ashes_failure_wrong_card_name(
    db_session, full_game_in_db
):
    "Verify that it fails if the card played is not 'Look into the Ashes'."
    game, player, event_card = setup_event_test(db_session, full_game_in_db)
    service = CardService(db=db_session)

    event_card.name = "Wrong Event Card"
    db_session.commit()

    with pytest.raises(HTTPException) as exc_info:
        service.look_into_the_ashes_event(
            game_id=game.id, player_id=player.id, card_event_id=event_card.id
        )

    assert exc_info.value.status_code == 400
    assert (
        "The provided card ID is not 'Look into the ashes'"
        in exc_info.value.detail
    )


def test_look_into_the_ashes_failure_wrong_card_ubication(
    db_session, full_game_in_db
):
    "Verify that it fails if the card is not in your hand."
    game, player, event_card = setup_event_test(db_session, full_game_in_db)
    service = CardService(db=db_session)

    event_card.ubication = "SET"
    db_session.commit()

    with pytest.raises(HTTPException) as exc_info:
        service.look_into_the_ashes_event(
            game_id=game.id, player_id=player.id, card_event_id=event_card.id
        )

    assert exc_info.value.status_code == 400
    assert (
        "You can only play event cards from your hand."
        in exc_info.value.detail
    )


def test_look_into_the_ashes_failure_not_found(db_session, full_game_in_db):
    "Checks for errors due to missing items (game, player, card)."
    game, player, event_card = setup_event_test(db_session, full_game_in_db)
    service = CardService(db=db_session)

    with pytest.raises(HTTPException) as exc_info:
        service.look_into_the_ashes_event(
            game_id=game.id, player_id=player.id, card_event_id=99999
        )
    assert exc_info.value.status_code == 404
    assert "Event card not found" in exc_info.value.detail

    with pytest.raises(HTTPException) as exc_info:
        service.look_into_the_ashes_event(
            game_id=game.id, player_id=99999, card_event_id=event_card.id
        )
    assert exc_info.value.status_code == 403
    assert "Player not in this game" in exc_info.value.detail

    with pytest.raises(HTTPException) as exc_info:
        service.look_into_the_ashes_event(
            game_id=99999, player_id=player.id, card_event_id=event_card.id
        )
    assert exc_info.value.status_code == 404
    assert "Game not found" in exc_info.value.detail
