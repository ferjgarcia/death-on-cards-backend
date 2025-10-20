import pytest
from datetime import date
from app.models.db import Base
from app.card.models import Card
from app.card.services import CardService
from app.game.models import Game
from app.player.models import Player
from conftest import db_session, full_game_in_db
from unittest.mock import patch
from app.player.dtos import Rol
from sqlalchemy import select
from fastapi import HTTPException
from app.card.dtos import CardType
import random


def test_create_deck_creates_cards_and_assigns_to_players(
    db_session, full_game_in_db
):
    "Verify that cards are created, assigned correctly, and belong to the game."
    card_service = CardService(db=db_session)
    cards = card_service.create_deck_and_deal(full_game_in_db.id)

    assert len(cards) > 0, "No letters were created"
    assert all(
        c.game_id == full_game_in_db.id for c in cards
    ), "There are cards without an associated game"

    for player in full_game_in_db.player:
        hand_cards = [
            c
            for c in cards
            if c.player_id == player.id and c.ubication == "HAND"
        ]
        assert (
            len(hand_cards) == 6
        ), f"Player {player.name} does not have 6 cards (5 + 1 'Not so fast...')"
        assert any(
            c.name == "Not so fast..." for c in hand_cards
        ), f"{player.name} doesn't have his 'Not so fast...' card"

    deck_cards = [c for c in cards if c.ubication == "DECK"]
    assert len(deck_cards) > 0, "The deck has no cards left"


def test_get_deck_and_discard_handling(db_session, full_game_in_db):
    """
    Verifies that the services correctly return the deck count (DECK)
    and the discard list (DISCARD), validating the initial state and the state after
    the discard performed with the 'discard_card' method.
    """
    card_service = CardService(db=db_session)
    game_id = full_game_in_db.id

    card_service.create_deck_and_deal(game_id)

    result_initial_deck = card_service.get_deck_count(game_id)
    result_initial_discard = card_service.get_top_discard(game_id)

    initial_deck_count = result_initial_deck.get("deck_count", 0)
    initial_discard_list = result_initial_discard.get("top_discards", [])

    assert initial_deck_count > 0, "The regular deck (DECK) must not be empty."

    assert (
        len(initial_discard_list) == 0
    ), "The discard pile (top_discards) must be empty at the start."

    card_to_discard = (
        db_session.query(Card)
        .filter(Card.game_id == game_id, Card.ubication == "HAND")
        .first()
    )

    if (
        card_to_discard
        and hasattr(card_to_discard, "player_id")
        and card_to_discard.player_id
    ):
        original_deck_size = initial_deck_count
        discarded_card_name = card_to_discard.name
        player_id_to_use = card_to_discard.player_id

        full_game_in_db.current_turn = player_id_to_use
        db_session.add(full_game_in_db)
        db_session.commit()

        card_service.discard_card(
            game_id, player_id_to_use, [card_to_discard.id]
        )

    else:
        pytest.fail(
            "Setup failed: No card found in 'HAND' with player_id to simulate discard with serve."
        )

    result_updated_deck = card_service.get_deck_count(game_id)
    result_updated_discard = card_service.get_top_discard(game_id)

    updated_deck_count = result_updated_deck.get("deck_count", 0)
    updated_discard_list = result_updated_discard.get("last_discard", [])

    assert (
        updated_deck_count == original_deck_size
    ), "The regular deck should not change size."

    assert (
        len(updated_discard_list) == 1
    ), "The discard pile must contain 1 card."

    assert (
        updated_discard_list[0].get("name") == discarded_card_name
    ), "The name of the discarded card must match."

    result_updated_deck = card_service.get_deck_count(game_id)
    result_updated_discard = card_service.get_top_discard(game_id)

    updated_deck_count = result_updated_deck.get("deck_count", 0)
    updated_discard_list = result_updated_discard.get("last_discard", [])

    assert (
        updated_deck_count == original_deck_size
    ), "The regular deck should not change size."

    assert (
        len(updated_discard_list) == 1
    ), "The discard pile must contain 1 card."

    assert (
        updated_discard_list[0].get("name") == discarded_card_name
    ), "The name of the discarded card must match."


def test_decks_are_independent_between_games(db_session):
    "Verify that each game has its own deck and no cards are shared."
    from datetime import date

    game1 = Game(
        name="Game 1", is_public=True, status="CREATED", max_players=3
    )
    game1.player = [
        Player(
            name=f"P1-{i}",
            avatar_id=1,
            birthday=date.today(),
            rol="DETECTIVE",
            is_host=(i == 0),
        )
        for i in range(3)
    ]
    db_session.add(game1)

    game2 = Game(
        name="Game 2", is_public=True, status="CREATED", max_players=3
    )
    game2.player = [
        Player(
            name=f"P2-{i}",
            avatar_id=2,
            birthday=date.today(),
            rol="DETECTIVE",
            is_host=(i == 0),
        )
        for i in range(3)
    ]
    db_session.add(game2)

    db_session.commit()

    service = CardService(db=db_session)
    cards_game1 = service.create_deck_and_deal(game1.id)
    cards_game2 = service.create_deck_and_deal(game2.id)

    ids_game1 = {c.id for c in cards_game1}
    ids_game2 = {c.id for c in cards_game2}

    assert ids_game1.isdisjoint(
        ids_game2
    ), "Se detectaron cartas compartidas entre partidas"

    assert all(c.game_id == game1.id for c in cards_game1)
    assert all(c.game_id == game2.id for c in cards_game2)


def test_create_deck_break_line(db_session, full_game_in_db):
    game = full_game_in_db
    service = CardService(db_session)

    fake_specs = [
        (
            {"name": "Fake Card", "type": "EVENT", "ubication": "DECK"},
            2,
        )  # < 5 * num_players
    ]

    with patch("app.card.services.MASTER_CARD_SPECS", fake_specs):
        new_cards = service.create_deck_and_deal(game.id)

    assert new_cards


def setup_game_and_players(db_session, num_players: int):
    """Función de ayuda para crear una partida y jugadores para el testeo de roles."""
    game = Game(
        name=f"Role Test Game {num_players}",
        is_public=True,
        status="IN PROGRESS",
        max_players=num_players,
    )
    game.player = [
        Player(
            name=f"P{i}",
            avatar_id=i,
            birthday=date.today(),
            rol=Rol.DETECTIVE if num_players >= 3 else None,
            is_host=(i == 1),
        )
        for i in range(1, num_players + 1)
    ]
    db_session.add(game)
    db_session.commit()
    db_session.refresh(game)
    return game


def check_role_assignment(
    db_session, game_id, num_players, expected_accomplice: bool
):
    """
    Check the DB status (player roles and cards) after assignment.
    """
    players = db_session.scalars(
        select(Player).filter(Player.game_id == game_id)
    ).all()

    murderers = [p for p in players if p.rol == Rol.MURDERER]
    accomplices = [p for p in players if p.rol == Rol.ACCOMPLICE]
    detectives = [p for p in players if p.rol == Rol.DETECTIVE]

    assert len(murderers) == 1, "There must be exactly one Killer."
    assert len(accomplices) == (
        1 if expected_accomplice else 0
    ), f"There must be {1 if expected_accomplice else 0} Accomplice(s)."
    assert len(detectives) == num_players - len(murderers) - len(
        accomplices
    ), "El resto deben ser Detectives."

    if expected_accomplice:
        assert (
            murderers[0].id != accomplices[0].id
        ), "The Murderer and the Accomplice must be different players."

    cards = db_session.scalars(
        select(Card).filter(
            Card.game_id == game_id, Card.type == CardType.SECRET
        )
    ).all()

    assert (
        len(cards) == num_players * 3
    ), f"There must be {num_players * 3} secret cards in total."

    for player in players:
        player_cards = [c for c in cards if c.player_id == player.id]
        assert (
            len(player_cards) == 3
        ), f"Player {player.name} must have 3 secret cards."

        murderer_card = sum(
            1 for c in player_cards if c.name == "YOU'RE THE MURDERER!!"
        )
        accomplice_card = sum(
            1 for c in player_cards if c.name == "YOU'RE THE ACCOMPLICE!"
        )
        filler_card = sum(1 for c in player_cards if c.name == "S")

        if player.rol == Rol.MURDERER:
            assert (
                murderer_card == 1
                and accomplice_card == 0
                and filler_card == 2
            ), f"Killer {player.name} has the wrong set."
        elif player.rol == Rol.ACCOMPLICE:
            assert (
                murderer_card == 0
                and accomplice_card == 1
                and filler_card == 2
            ), f"Accomplice {player.name} has the wrong set."
        else:  # Detective
            assert (
                murderer_card == 0
                and accomplice_card == 0
                and filler_card == 3
            ), f"Detective {player.name} has the wrong set."

        for card in player_cards:
            assert card.type == CardType.SECRET
            assert card.is_visible == False


@pytest.mark.parametrize(
    "num_players, expected_accomplice",
    [
        (3, False),  # 1 Murderer, 2 Detectives
        (5, True),  # 1 Murderer, 1 Accomplice, 3 Detectives
        (6, True),  # 1 Murderer, 1 Accomplice, 4 Detectives
    ],
)
def test_deal_secret_roles_assigns_and_persists_correctly(
    db_session, num_players, expected_accomplice
):
    """
    Verifies the correct assignment and persistence of roles and secret cards
    for games with 3 (without an accomplice) and 5+ (with an accomplice) players.
    """

    game = setup_game_and_players(db_session, num_players)
    service = CardService(db=db_session)

    secret_cards = service.deal_secret_roles(game)

    # ASSERTIONS:
    assert len(secret_cards) == num_players * 3

    check_role_assignment(
        db_session, game.id, num_players, expected_accomplice
    )


def test_deal_secret_roles_handles_generic_exception_and_rolls_back(
    db_session,
):
    """
    Verifies that if an unexpected error (not HTTPException) occurs during the distribution,
    it is caught, the transaction is rolled back, and an HTTPException 500 is thrown.
    """
    game = setup_game_and_players(db_session, 4)
    service = CardService(db=db_session)

    with patch(
        "app.card.services.random.sample",
        side_effect=ValueError("Error forzado de prueba"),
    ):

        with pytest.raises(HTTPException) as exc_info:
            service.deal_secret_roles(game)

        assert exc_info.value.status_code == 500
        assert "Error forzado de prueba" in exc_info.value.detail

    cards_in_db = db_session.scalars(
        select(Card).filter_by(game_id=game.id, type=CardType.SECRET)
    ).all()
    assert (
        len(cards_in_db) == 0
    ), "No deberían existir cartas secretas en la DB tras un error."


def test_deal_secret_roles_handles_http_exception_and_rolls_back(db_session):
    """
    Verifies that if an HTTPException is thrown inside the function,
    it is propagated correctly and the transaction is rolled back.
    """
    # SETUP
    game = setup_game_and_players(db_session, 5)
    service = CardService(db=db_session)

    error_a_lanzar = HTTPException(
        status_code=400, detail="There aren't enough players to choose from"
    )
    with patch("app.card.services.random.sample", side_effect=error_a_lanzar):

        with pytest.raises(HTTPException) as exc_info:
            service.deal_secret_roles(game)

        assert exc_info.value.status_code == 400
        assert (
            exc_info.value.detail
            == "There aren't enough players to choose from"
        )

    cards_in_db = db_session.scalars(
        select(Card).filter_by(game_id=game.id, type=CardType.SECRET)
    ).all()
    assert (
        len(cards_in_db) == 0
    ), "There should be no secret letters in the DB after a mistake."


def test_discard_card_raises_exception_if_game_not_found(db_session):
    "Verify that a 404 error is thrown if the game does not exist."
    service = CardService(db=db_session)

    with pytest.raises(HTTPException) as exc_info:
        service.discard_card(game_id=999, player_id=1, cards_id=[101])

    assert exc_info.value.status_code == 404
    assert "Game not found" in exc_info.value.detail


def test_discard_card_raises_exception_if_player_not_in_game(
    db_session, full_game_in_db
):
    "Verifies that a 403 error is thrown if the player does not belong to the game."
    game = full_game_in_db

    intruder = Player(
        name="Intruder",
        avatar_id=1,
        birthday=date.today(),
        rol="DETECTIVE",
        is_host=False,
        game_id=4,
    )
    db_session.add(intruder)
    db_session.commit()

    service = CardService(db=db_session)

    with pytest.raises(HTTPException) as exc_info:
        service.discard_card(
            game_id=game.id, player_id=intruder.id, cards_id=[101]
        )

    assert exc_info.value.status_code == 403
    assert "Player not in this game" in exc_info.value.detail


def test_discard_card_raises_exception_if_not_player_turn(
    db_session, full_game_in_db
):
    "Verifies that a 403 error is thrown if it is not the player's turn."
    game = full_game_in_db
    player1 = game.player[0]
    player2 = game.player[1]

    game.status = "IN_PROGRESS"
    game.current_turn = player1.id
    db_session.commit()

    card_for_p2 = Card(
        name="Test Card",
        type="EVENT",
        game=game,
        player=player2,
        ubication="HAND",
        is_visible=False,
    )
    db_session.add(card_for_p2)
    db_session.commit()

    service = CardService(db=db_session)

    with pytest.raises(HTTPException) as exc_info:
        # Player 2 attempts to discard, but it is player 1's turn
        service.discard_card(
            game_id=game.id, player_id=player2.id, cards_id=[card_for_p2.id]
        )

    assert exc_info.value.status_code == 403
    assert "Not your turn" in exc_info.value.detail


@pytest.mark.parametrize("invalid_list", [[], None, "no es una lista"])
def test_discard_card_raises_exception_for_invalid_card_list(
    db_session, full_game_in_db, invalid_list
):
    "Check for error 400 if the card ID list is invalid (empty, null, etc.)."
    game = full_game_in_db
    host = game.player[0]

    game.status = "IN_PROGRESS"
    game.current_turn = host.id
    db_session.commit()

    service = CardService(db=db_session)

    with pytest.raises(HTTPException) as exc_info:
        service.discard_card(
            game_id=game.id, player_id=host.id, cards_id=invalid_list
        )

    assert exc_info.value.status_code == 400
    assert "Invalid card ID list" in exc_info.value.detail


def test_discard_card_raises_exception_if_card_not_in_hand(
    db_session, full_game_in_db
):
    """Check for error 400 if you try to discard a card that is not in the player's hand."""
    game = full_game_in_db
    host = game.player[0]

    game.status = "IN_PROGRESS"
    game.current_turn = host.id
    service = CardService(db=db_session)
    service.create_deck_and_deal(game.id)
    db_session.commit()

    valid_card_in_hand = (
        db_session.query(Card)
        .filter(Card.player_id == host.id, Card.ubication == "HAND")
        .first()
    )
    assert valid_card_in_hand is not None

    card_in_deck = (
        db_session.query(Card)
        .filter(Card.game_id == game.id, Card.ubication == "DECK")
        .first()
    )
    assert card_in_deck is not None

    with pytest.raises(HTTPException) as exc_info_deck:
        service.discard_card(
            game_id=game.id, player_id=host.id, cards_id=[card_in_deck.id]
        )
    assert exc_info_deck.value.status_code == 400
    assert "One or more cards not in your hand" in exc_info_deck.value.detail

    with pytest.raises(HTTPException) as exc_info_mixed:
        service.discard_card(
            game_id=game.id,
            player_id=host.id,
            cards_id=[valid_card_in_hand.id, 999],
        )
    assert exc_info_mixed.value.status_code == 400
    assert "One or more cards not in your hand" in exc_info_mixed.value.detail


def test_discard_card_hides_previously_visible_card(
    db_session, full_game_in_db
):
    """
    Verify that when discarding a new card, the card that was previously on top of the discard pile (visible) is now hidden (is_visible = False).
    """
    # --- SETUP ---
    game = full_game_in_db
    host = game.player[0]
    player2 = game.player[1]

    game.status = "IN_PROGRESS"
    service = CardService(db=db_session)
    service.create_deck_and_deal(game.id)
    db_session.commit()

    # Simulate a previous discard: We move a card from player2's hand to the discard pile
    # and mark it as visible, as if it were the previous top of the pile.
    previous_discarded_card = (
        db_session.query(Card).filter(Card.player_id == player2.id).first()
    )
    assert (
        previous_discarded_card is not None
    ), "Setup fallido: Player2 no tiene cartas."

    previous_discarded_card.ubication = "DISCARD"
    previous_discarded_card.is_visible = True
    previous_discarded_card.player_id = None
    db_session.commit()

    previous_card_id = previous_discarded_card.id

    game.current_turn = host.id
    db_session.commit()

    card_to_discard_now = (
        db_session.query(Card).filter(Card.player_id == host.id).first()
    )
    assert (
        card_to_discard_now is not None
    ), "Setup failed: Host has no cards to discard."

    # --- ACTION ---
    service.discard_card(
        game_id=game.id, player_id=host.id, cards_id=[card_to_discard_now.id]
    )

    # --- ASSERT ---
    db_session.refresh(previous_discarded_card)

    assert (
        previous_discarded_card.is_visible == False
    ), "The card that was previously on top of the discard"
    "pile was not hidden."

    db_session.refresh(card_to_discard_now)
    assert (
        card_to_discard_now.is_visible == True
    ), "The new discarded card should now be the visible one."
