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

def setup_player_hand_for_set(
    db: Session, 
    player: Player, 
    card_name: str, 
    count: int, 
    clear_hand: bool = True # ⭐️ NUEVO PARÁMETRO
) -> list[int]:
    """Crea y asigna las cartas necesarias para que el jugador pueda jugar un conjunto."""
    card_ids = []
    
    # ⭐️ LÓGICA DE BORRADO CONDICIONAL
    if clear_hand:
        db.query(Card).filter(Card.player_id == player.id, Card.ubication == "HAND").delete()
    # Crear las cartas con el nombre y ubicación correctos
    for i in range(count):
        new_card = Card(
            game_id=player.game_id, 
            player_id=player.id, 
            name=card_name, 
            type="DETECTIVE", 
            ubication="HAND",
            is_visible=False
        )
        db.add(new_card)
        db.flush() 
        card_ids.append(new_card.id)

    db.commit()
    return card_ids

# --- UTILIDAD: Crear un set de cartas "bajado" por un jugador ---
def setup_player_set(
    db: Session, 
    player: Player, 
    card_name: str, 
    count: int
) -> list[int]:
    """Crea y asigna un conjunto de cartas en la ubicación 'SET' para un jugador."""

    card_ids = []
    for i in range(count):
        new_card = Card(
            game_id=player.game_id, 
            player_id=player.id, 
            name=card_name, 
            type="DETECTIVE", 
            ubication="SET", # <-- La clave es que ya están en SET
            is_visible=True
        )
        db.add(new_card)
        db.flush()
        card_ids.append(new_card.id)
    
    db.commit()
    return card_ids

# ==============================================================================
#  TESTS PARA ROBAR SET (STEAL_SET)
# ==============================================================================

def test_steal_set_success(client: TestClient, full_game_in_db: Game, db_session: Session):
    """Verifica que un jugador puede robar un set de un oponente en su turno."""
    game_id = full_game_in_db.id
    thief = next((p for p in full_game_in_db.player if p.is_host), None)
    victim = next((p for p in full_game_in_db.player if not p.is_host), None)
    
    card_event = Card(
            game_id=thief.game_id, 
            player_id=thief.id, 
            name="Another Victim", 
            type="EVENT", 
            ubication="HAND",
            is_visible=False
        )
    db_session.add(card_event)
    db_session.flush()
    
    # 1. Preparación: Es el turno del ladrón y la víctima tiene un set en la mesa.
    thief_token = jwt.encode({"sub": str(thief.id), "game_id": game_id}, SECRET_KEY, algorithm=ALGORITHM)
    full_game_in_db.current_turn = thief.id
    db_session.commit()

    # La víctima tiene un set de 3 cartas "Miss Marple"
    stolen_card_ids = setup_player_set(db_session, victim, CARD_NAME_3_COUNT, 3)
    
    # 2. ACT: El ladrón intenta robar el set.
    response = client.post(
        "/card/event/steal-set", # Asegúrate que la ruta sea la correcta en tu router
        json={
            "card_event_id": card_event.id,
            "cards_id": stolen_card_ids
            },
        headers={"Authorization": f"Bearer {thief_token}"}
    )
    
    # 3. ASSERT
    assert response.status_code == 200, f"Fallo al robar el set: {response.text}"
    
    response_data = response.json()
    played_cards_list = response_data["stolen_cards"] 
    assert len(played_cards_list) == 3
    
    # Verificar en la BD que el nuevo dueño de las cartas es el ladrón
    for card_id in stolen_card_ids:
        card_in_db = db_session.get(Card, card_id)
        assert card_in_db is not None
        assert card_in_db.player_id == thief.id


def test_steal_set_from_yourself(client: TestClient, full_game_in_db: Game, db_session: Session):
    """Verifica que un jugador no puede robarse a sí mismo."""
    game_id = full_game_in_db.id
    player = next((p for p in full_game_in_db.player if p.is_host), None)
    
    card_event = Card(
            game_id=player.game_id, 
            player_id=player.id, 
            name="Another Victim", 
            type="EVENT", 
            ubication="HAND",
            is_visible=False
        )
    
    db_session.add(card_event)
    db_session.flush()
    
    player_token = jwt.encode({"sub": str(player.id), "game_id": game_id}, SECRET_KEY, algorithm=ALGORITHM)
    full_game_in_db.current_turn = player.id
    db_session.commit()
    
    # El propio jugador tiene un set
    own_set_ids = setup_player_set(db_session, player, CARD_NAME_3_COUNT, 3)
    
    response = client.post(
        "/card/event/steal-set",
        json={
            "card_event_id": card_event.id,
            "cards_id": own_set_ids
            },
        headers={"Authorization": f"Bearer {player_token}"}
    )
    
    assert response.status_code == 400
    assert response.json()["detail"] == "You cannot steal from yourself"


def test_steal_set_cards_not_in_set(client: TestClient, full_game_in_db: Game, db_session: Session):
    """Verifica que no se pueden robar cartas que no están en un set (ej. en la mano)."""
    game_id = full_game_in_db.id
    thief = next((p for p in full_game_in_db.player if p.is_host), None)
    victim = next((p for p in full_game_in_db.player if not p.is_host), None)
    
    card_event = Card(
            game_id=thief.game_id, 
            player_id=thief.id, 
            name="Another Victim", 
            type="EVENT", 
            ubication="HAND",
            is_visible=False
        )
    
    db_session.add(card_event)
    db_session.flush()
       
    thief_token = jwt.encode({"sub": str(thief.id), "game_id": game_id}, SECRET_KEY, algorithm=ALGORITHM)
    full_game_in_db.current_turn = thief.id
    db_session.commit()
    
    # Las cartas están en la MANO de la víctima, no en un SET
    cards_in_hand_ids = setup_player_hand_for_set(db_session, victim, CARD_NAME_3_COUNT, 3)
    
    response = client.post(
        "/card/event/steal-set",
        json={
            "card_event_id": card_event.id,
            "cards_id": cards_in_hand_ids
            },
        headers={"Authorization": f"Bearer {thief_token}"}
    )
    
    assert response.status_code == 400
    assert response.json()["detail"] == "You can only steal cards that are part of a set"


def test_steal_set_from_multiple_players(client: TestClient, full_game_in_db: Game, db_session: Session):
    """Verifica que no se pueden robar cartas de sets de diferentes jugadores a la vez."""
    game_id = full_game_in_db.id
    # Necesitamos 3 jugadores para esta prueba
    players = full_game_in_db.player
    thief, victim1, victim2 = players[0], players[1], players[2]

    thief_token = jwt.encode({"sub": str(thief.id), "game_id": game_id}, SECRET_KEY, algorithm=ALGORITHM)
    full_game_in_db.current_turn = thief.id
    db_session.commit()
    
    # Cada víctima tiene su propio set
    victim1_set_ids = setup_player_set(db_session, victim1, CARD_NAME_3_COUNT, 1)
    victim2_set_ids = setup_player_set(db_session, victim2, CARD_NAME_2_COUNT, 1)
    card_event = Card(
            game_id=thief.game_id, 
            player_id=thief.id, 
            name="Another Victim", 
            type="EVENT", 
            ubication="HAND",
            is_visible=False
    )
    db_session.add(card_event)
    db_session.flush()
    db_session.commit()

    # Intentamos robar una carta de cada uno
    cards_to_steal = victim1_set_ids + victim2_set_ids
    
    response = client.post(
        "/card/event/steal-set",
        json={
            "card_event_id": card_event.id,
            "cards_id": cards_to_steal
            },
        headers={"Authorization": f"Bearer {thief_token}"}
    )
    
    assert response.status_code == 400
    assert response.json()["detail"] == "The selected cards do not belong to the same player"