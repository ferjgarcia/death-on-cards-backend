"""Tests de integración para los endpoints de cartas (/cards)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.card.models import Card
from app.game.models import Game
from conftest import db_session

CARDS_PER_PLAYER = 6

# --- TEST: Obtener cartas por jugador (Mano) ---
def test_get_cards_by_player_endpoint(client: TestClient, full_game_in_db: Game):
    """
    Verifica que /cards/player/{player_id} devuelve SOLO las cartas en mano del jugador (6 cartas).
    """
    game_id = full_game_in_db.id
    
    host = None
    for player in full_game_in_db.player:
        if player.is_host:
            host = player
            break
    assert host is not None, "No se encontró el host en la partida de prueba."
    from jose import jwt as jose_jwt
    from settings import SECRET_KEY, ALGORITHM
    host_token =  jose_jwt.encode(
            {"sub": str(host.id), "game_id": game_id}, 
            SECRET_KEY, 
            algorithm=ALGORITHM
        )
    
    response = client.post("/games/start", headers={"Authorization": f"Bearer {host_token}"})
    assert response.status_code == 200, f"Error al iniciar la partida: {response.text}"
    # ACT 2: Obtener las cartas del jugador
    
    response = client.get("card/player/getcards", headers={"Authorization": f"Bearer {host_token}"}) 
    assert response.status_code == 200, f"Error al obtener cartas por jugador: {response.text}"

    cards = response.json()
    
    # ASSERT
    assert len(cards) == CARDS_PER_PLAYER, \
        f"El jugador debería tener {CARDS_PER_PLAYER} cartas en mano, tiene {len(cards)}"
        
def test_get_cards_by_player_no_auth(client: TestClient):
    """
    Verify that accessing /cards/player/{player_id} without authentication returns 401.
    """
    response = client.get("/card/player/getcards")
    assert response.status_code == 401, "Debería retornar 401 sin token de autenticación"

def test_get_cards_by_player_internal_error(client: TestClient, monkeypatch):
    """
    Simula un error interno en /cards/player/{player_id} y verifica que retorna 500.
    """
    from app.card.endpoints import card_router
    from fastapi import FastAPI
    from jose import JWTError
    
    app = FastAPI()
    app.include_router(card_router)
    
    def mock_decode(*args, **kwargs):
        raise Exception("Simulated internal error")
    
    monkeypatch.setattr("jose.jwt.decode", mock_decode)
    response = client.get("/card/player/getcards", headers={"Authorization": "Bearer faketoken"})
    assert response.status_code == 500, "Debería retornar 500 en caso de error interno"
    assert response.json()["detail"] == "Internal server error", "Detalle del error incorrecto"
    
# --- TEST: Descartar cartas ---
def test_discard_card_endpoint(client: TestClient, full_game_in_db: Game, db_session: Session):
    """
    Verifica que /cards/discard permite descartar cartas correctamente.
    """
    game_id = full_game_in_db.id
    
    host = None
    for player in full_game_in_db.player:
        if player.is_host:
            host = player
            break
    assert host is not None, "No se encontró el host en la partida de prueba."
    from jose import jwt as jose_jwt
    from settings import SECRET_KEY, ALGORITHM
    host_token =  jose_jwt.encode(
            {"sub": str(host.id), "game_id": game_id}, 
            SECRET_KEY, 
            algorithm=ALGORITHM
        )
    
    response = client.post("/games/start", headers={"Authorization": f"Bearer {host_token}"})
    assert response.status_code == 200, f"Error al iniciar la partida: {response.text}"
    
    db_session.refresh(full_game_in_db)
    
    # ACT 2: Obtener las cartas del jugador
    response = client.get("card/player/getcards", headers={"Authorization": f"Bearer {host_token}"})
    
    assert response.status_code == 200, f"Error al obtener cartas por jugador: {response.text}"
    cards = response.json()
    assert len(cards) > 0, "El jugador no tiene cartas para descartar"
    # print(f"Cartas en mano antes de descartar: {cards}\n")
    
    card_ids_to_discard = [cards[0]['id'], cards[1]['id']]  # Descartar las primeras dos cartas
    # print(f"Cartas a descartar: {card_ids_to_discard}\n")
    # ACT 3: Descartar las cartas
    discard_response = client.post(
        "/card/discard", 
        json={"cards_id": card_ids_to_discard}, 
        headers={"Authorization": f"Bearer {host_token}"}
    )
    # print(f"Respuesta al descartar cartas: {discard_response.json()}\n")
    assert discard_response.status_code == 200, f"Error al descartar cartas: {discard_response.text}"
    
    discarded_data = discard_response.json()
    
    # ASSERT
    assert "discarded_cards" in discarded_data, "La respuesta debería contener 'discarded_cards'"
    discarded_cards = discarded_data["discarded_cards"]
    assert len(discarded_cards) == len(card_ids_to_discard), \
        f"Deberían haberse descartado {len(card_ids_to_discard)} cartas, pero se descartaron {len(discarded_cards)}"
    
def test_discard_card_websocket_notification(client: TestClient, full_game_in_db: Game, db_session: Session, monkeypatch):
    """
    Verifica que /cards/discard envía el mensaje correcto por WebSocket.
    """
    game_id = full_game_in_db.id
    
    # Obtener el host del juego
    host = None
    for player in full_game_in_db.player:
        if player.is_host:
            host = player
            break
    assert host is not None, "No se encontró el host en la partida de prueba."
    
    from jose import jwt as jose_jwt
    from settings import SECRET_KEY, ALGORITHM
    host_token = jose_jwt.encode(
        {"sub": str(host.id), "game_id": game_id}, 
        SECRET_KEY, 
        algorithm=ALGORITHM
    )
    
    # Iniciar la partida
    response = client.post("/games/start", headers={"Authorization": f"Bearer {host_token}"})
    assert response.status_code == 200, f"Error al iniciar la partida: {response.text}"
    
    db_session.refresh(full_game_in_db)
    
    # Obtener las cartas del jugador
    response = client.get("card/player/getcards", headers={"Authorization": f"Bearer {host_token}"})
    assert response.status_code == 200, f"Error al obtener cartas por jugador: {response.text}"
    cards = response.json()
    assert len(cards) > 0, "El jugador no tiene cartas para descartar"
    
    card_ids_to_discard = [cards[0]['id'], cards[1]['id']]  # Descartar las primeras dos cartas
    
    # Mock para interceptar la notificación por WebSocket
    async def mock_notify_cards_discard(game_id, player_id, player_name, amount):
        assert game_id == full_game_in_db.id, "El game_id enviado por WebSocket es incorrecto"
        assert player_id == host.id, "El player_id enviado por WebSocket es incorrecto"
        assert player_name == host.name, "El nombre del jugador enviado por WebSocket es incorrecto"
        assert amount == len(card_ids_to_discard), f"El número de cartas descartadas enviado por WebSocket es incorrecto: {amount}"
    
    monkeypatch.setattr("app.websocket.manager.websocket_manager.notify_cards_discard", mock_notify_cards_discard)
    
    # Descartar las cartas
    discard_response = client.post(
        "/card/discard", 
        json={"cards_id": card_ids_to_discard}, 
        headers={"Authorization": f"Bearer {host_token}"}
    )
    assert discard_response.status_code == 200, f"Error al descartar cartas: {discard_response.text}"