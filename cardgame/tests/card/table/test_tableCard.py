# tests/card/table

import pytest
from conftest import db_session
from app.card.models import Card
from app.game.models import Game

"""Tests para la correcta definicion del modelo Card y su relacion con Game."""
# ----------------------------------------------------------------------
# Model Integrity and Relationship Tests
# ----------------------------------------------------------------------


def test_card_model_creation(db_session):
    """Verifica que un objeto Card pueda ser creado y persistido."""
    game = Game(name="TestGame", status="CREATED", max_players=4)

    db_session.add(game)
    db_session.commit()

    card = Card(
        name="card",
        type="DETECTIVE",
        ubication="DECK",
        is_visible=False,
        game_id=game.id,
    )

    db_session.add(card)
    db_session.commit()

    retrieved_card = db_session.get(Card, card.id)
    assert retrieved_card is not None
    assert retrieved_card.name == "card"
    assert retrieved_card.game_id == game.id


def test_game_card_relationship(db_session):
    """
    Verify that the two-way relationship Game.cards and Card.game works.
    """
    # 1. Create Game
    game = Game(name="RelacionTest", status="IN_PROGRESS", max_players=4)
    db_session.add(game)
    db_session.commit()

    # 2. Create Cards
    card1 = Card(
        name="Card1",
        type="DETECTIVE",
        ubication="DECK",
        is_visible=False,
    )
    card2 = Card(
        name="card2",
        type="DETECTIVE",
        ubication="DECK",
        is_visible=False,
    )

    # Assign the cards to the game
    game.cards.append(card1)
    game.cards.append(card2)

    db_session.commit()

    # 3. VERIFICATION 1: Game a Card (One-to-Many)
    # Refresh DB
    retrieved_game = db_session.get(Game, game.id)
    assert len(retrieved_game.cards) == 2
    assert retrieved_game.cards[0].name == "Card1"

    # 4. VERIFICATION 2: Card a Game (Many-to-One)
    retrieved_card1 = db_session.query(Card).filter(Card.name == "Card1").one()
    assert retrieved_card1.game.name == "RelacionTest"
    assert retrieved_card1.game_id == game.id


def test_cascade_delete(db_session):
    """
    Verify that when deleting a Game, all its Cards are automatically deleted thanks to cascade="all, delete-orphan.
    """
    game = Game(name="DeleteTest", status="CREATED", max_players=4)
    card = Card(
        name="Card1",
        type="DETECTIVE",
        ubication="DECK",
        is_visible=False,
    )
    game.cards.append(card)

    db_session.add(game)
    db_session.commit()

    # We ensure that the item and the letter exist
    game_id = game.id
    card_id = card.id
    assert db_session.get(Game, game_id) is not None
    assert db_session.get(Card, card_id) is not None

    # Delete Game
    db_session.delete(game)
    db_session.commit()

    # Verify that both were deleted
    assert db_session.get(Game, game_id) is None
    assert db_session.get(Card, card_id) is None


def test_exclusive_card_ownership(db_session):
    """
    Verify that a Card associated with Game A does not appear in Game B.
    """
    # 1. Create two Games
    game_a = Game(name="Game A", status="CREATED", max_players=2)
    game_b = Game(name="Game B", status="CREATED", max_players=2)

    # 2. Create one card asociate in just one game
    card = Card(
        name="CardInGameA",
        game=game_a,
        type="DETECTIVE",
        ubication="HAND",
        is_visible=True,
    )

    db_session.add_all([game_a, game_b, card])
    db_session.commit()

    reloaded_game_a = db_session.get(Game, game_a.id)
    reloaded_game_b = db_session.get(Game, game_b.id)

    # 4. Verification 1: card  is Game A
    assert card.game_id == game_a.id
    assert len(reloaded_game_a.cards) == 1
    assert reloaded_game_a.cards[0].name == "CardInGameA"

    # 5. Verification 2: Game B NO have this carta
    assert len(reloaded_game_b.cards) == 0
