import pytest
from datetime import date
from app.models.db import Base
from app.card.models import Card
from app.card.services import CardService
from app.game.models import Game
from app.player.models import Player
from conftest import db_session, full_game_in_db
from unittest.mock import patch

def test_create_deck_creates_cards_and_assigns_to_players(db_session, full_game_in_db):
    """Verifica que se crean cartas, se asignan correctamente y pertenecen a la partida."""
    card_service = CardService(db=db_session)
    cards = card_service.create_deck_and_deal(full_game_in_db.id)

    # --- Validaciones generales ---
    assert len(cards) > 0, "No se crearon cartas"
    assert all(c.game_id == full_game_in_db.id for c in cards), "Hay cartas sin partida asociada"

    # --- Validar reparto a jugadores ---
    for player in full_game_in_db.player:  # ← corregido: player, no players
        hand_cards = [c for c in cards if c.player_id == player.id and c.ubication == "HAND"]
        assert len(hand_cards) == 6, f"El jugador {player.name} no tiene 6 cartas (5 + 1 'Not so fast...')"
        assert any(c.name == "Not so fast..." for c in hand_cards), f"{player.name} no tiene su carta 'Not so fast...'"

    # --- Validar que las cartas restantes quedan en el mazo ---
    deck_cards = [c for c in cards if c.ubication == "DECK"]
    assert len(deck_cards) > 0, "El mazo no tiene cartas restantes"


def test_decks_are_independent_between_games(db_session):
    """Verifica que cada partida tiene su propio mazo y no se comparten cartas."""
    from datetime import date

    game1 = Game(name="Game 1", is_public=True, status="CREATED", max_players=3)
    game1.player = [
        Player(name=f"P1-{i}", avatar_id=1, birthday=date.today(), rol="DETECTIVE", is_host=(i == 0))
        for i in range(3)
    ]
    db_session.add(game1)

    game2 = Game(name="Game 2", is_public=True, status="CREATED", max_players=3)
    game2.player = [
        Player(name=f"P2-{i}", avatar_id=2, birthday=date.today(), rol="DETECTIVE", is_host=(i == 0))
        for i in range(3)
    ]
    db_session.add(game2)

    db_session.commit()

    service = CardService(db=db_session)
    cards_game1 = service.create_deck_and_deal(game1.id)
    cards_game2 = service.create_deck_and_deal(game2.id)

    ids_game1 = {c.id for c in cards_game1}
    ids_game2 = {c.id for c in cards_game2}

    # --- Ninguna carta debe repetirse ---
    assert ids_game1.isdisjoint(ids_game2), "Se detectaron cartas compartidas entre partidas"

    # --- Todas las cartas pertenecen a su partida ---
    assert all(c.game_id == game1.id for c in cards_game1)
    assert all(c.game_id == game2.id for c in cards_game2)


def test_create_deck_break_line(db_session, full_game_in_db):
    game = full_game_in_db
    service = CardService(db_session)

    # Mockeamos MASTER_CARD_SPECS para generar pocas cartas DECK
    fake_specs = [
        ({"name": "Fake Card", "type": "EVENT", "ubication": "DECK"}, 2)  # < 5 * num_players
    ]

    with patch("app.card.services.MASTER_CARD_SPECS", fake_specs):
        new_cards = service.create_deck_and_deal(game.id)

    # Verificamos que el método se ejecutó y se devolvieron cartas
    assert new_cards

