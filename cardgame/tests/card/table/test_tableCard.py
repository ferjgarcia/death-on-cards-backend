# tests/card/table

import pytest
from conftest import db_session
from app.card.models import Card
from app.game.models import Game

"""Tests para la correcta definicion del modelo Card y su relacion con Game."""
# ----------------------------------------------------------------------
# Tests de Integridad del Modelo y Relación
# ----------------------------------------------------------------------

def test_card_model_creation(db_session):
    """Verifica que un objeto Card pueda ser creado y persistido."""
    game = Game(
        name="TestGame", 
        status="CREATED",
        max_players=4
        )

    db_session.add(game)
    db_session.commit()

    card = Card(
        name="card", 
        type="DETECTIVE",
        ubication="DECK", 
        is_visible=False,
        game_id=game.id # Se asocia al ID de la partida
    )
    
    db_session.add(card)
    db_session.commit()
    
    retrieved_card = db_session.get(Card, card.id)
    assert retrieved_card is not None
    assert retrieved_card.name == "card"
    assert retrieved_card.game_id == game.id

def test_game_card_relationship(db_session):
    """
    Verifica que la relación bidireccional Game.cards y Card.game funcione.
    """
    # 1. Crear Partida
    game = Game(
        name="RelacionTest", 
        status="IN_PROGRESS",
        max_players=4
        )
    db_session.add(game)
    db_session.commit()

    # 2. Crear Cartas asociadas a la partida usando la lista 'cards'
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
    
    # Asignamos las cartas a la partida a través de la relación ORM
    game.cards.append(card1)
    game.cards.append(card2)
    
    db_session.commit()
    
    # 3. VERIFICACIÓN 1: Game a Card (One-to-Many)
    # Refrescamos para obtener los datos de la DB
    retrieved_game = db_session.get(Game, game.id)
    assert len(retrieved_game.cards) == 2
    assert retrieved_game.cards[0].name == "Card1"
    
    # 4. VERIFICACIÓN 2: Card a Game (Many-to-One)
    retrieved_card1 = db_session.query(Card).filter(Card.name == "Card1").one()
    assert retrieved_card1.game.name == "RelacionTest"
    assert retrieved_card1.game_id == game.id

def test_cascade_delete(db_session):
    """
    Verifica que al borrar un Game, se borren automáticamente todas sus Cards 
    gracias a cascade="all, delete-orphan".
    """
    game = Game(
        name="DeleteTest", 
        status="CREATED",
        max_players=4
        )
    card = Card(
        name="Card1", 
        type="DETECTIVE",
        ubication="DECK", 
        is_visible=False,
    )
    game.cards.append(card)
    
    db_session.add(game)
    db_session.commit()
    
    # Aseguramos que la partida y la carta existen
    game_id = game.id
    card_id = card.id
    assert db_session.get(Game, game_id) is not None
    assert db_session.get(Card, card_id) is not None

    # Borrar la partida
    db_session.delete(game)
    db_session.commit()

    # Verificar que ambos fueron eliminados
    # CORREGIDO: Usando session.get()
    assert db_session.get(Game, game_id) is None
    # CORREGIDO: Usando session.get()
    assert db_session.get(Card, card_id) is None
    
def test_exclusive_card_ownership(db_session):
    """
    Verifica que una Card asociada a Game A no aparezca en Game B.
    """
    # 1. Crear dos partidas
    game_a = Game(name="Game A", status="CREATED", max_players=2)
    game_b = Game(name="Game B", status="CREATED", max_players=2)

    # 2. Crear una carta y asociarla SOLO a Game A
    card = Card(
        name="ExclusiveCard", 
        game=game_a, 
        type="DETECTIVE",
        ubication="HAND", 
        is_visible=True,
    )
    
    db_session.add_all([game_a, game_b, card])
    db_session.commit()
    
    # 3. Refrescar para asegurar que las colecciones están cargadas
    reloaded_game_a = db_session.get(Game, game_a.id)
    reloaded_game_b = db_session.get(Game, game_b.id)

    # 4. Verificación 1: La carta debe estar en Game A
    assert card.game_id == game_a.id
    assert len(reloaded_game_a.cards) == 1
    assert reloaded_game_a.cards[0].name == "ExclusiveCard"

    # 5. Verificación 2: Game B NO debe tener esta carta
    assert len(reloaded_game_b.cards) == 0