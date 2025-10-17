import pytest
from fastapi.testclient import TestClient
from fastapi import HTTPException
from unittest.mock import MagicMock, patch
from datetime import date
from typing import List, Dict, Any
from app.card.models import Card

from main import app
from app.models.db import get_db
from app.player.services import SECRET_KEY, ALGORITHM
from app.game.dtos import GameStatus
from app.websocket.manager import websocket_manager
from sqlalchemy.orm import Session
from app.game.models import Game
from jose import jwt as jose_jwt, JWTError 
from app.player.services import SECRET_KEY, ALGORITHM


# Definimos la URL
GAME_START_URL = "/games/start"
CARDS_PER_PLAYER = 6
FULL_DECK_SIZE = 62 
NOT_SO_FAST_NAME = "Not so fast..."
REGULAR_CARDS_COUNT = CARDS_PER_PLAYER - 1 # 5
CARDS_URL = "/cards"



class TestStartGame:

    # ------------------------------------------------
    # Caso 1: Inicio exitoso del juego por el host
    # ------------------------------------------------
    def test_start_game_success(self, client: TestClient, db_session: Session, game_in_db: Game):
        
        # 1. SETUP: Crear el Host (El primer jugador es automáticamente el host)
        player_data = {
            "name": "HostPlayer",
            "avatar_id": 1,
            "birthday": "2000-01-01"
        }
        
        # Ejecutar la llamada real para crear el host en la DB
        response_player = client.post(
            "/player/",
            json=player_data,
            params={"game_id": game_in_db.id}
        )
        
        assert response_player.status_code == 201
        player_response_data = response_player.json()
        host_id = player_response_data["player"][0]["id"]
        host_token = player_response_data["token"]
        game_id = game_in_db.id
        
        client.post(
            "/player/",
            json={"name": "Player2", "avatar_id": 2, "birthday": "2000-01-02"},
            params={"game_id": game_in_db.id}
        )

        # 1.2. Crear Jugador 3 (alcanza el mínimo de 3)
        client.post(
            "/player/",
            json={"name": "Player3", "avatar_id": 3, "birthday": "2000-01-03"},
            params={"game_id": game_in_db.id}
        )

        # 2. Mocking de Dependencias (solo Auth y WS)
        valid_payload = {"sub": str(host_id), "game_id": game_id}
        
        # Mocking: Apuntamos a la función/método tal como es importado y USADO en app.game.endpoints
        with patch("app.game.endpoints.jwt.decode", return_value=valid_payload), \
             patch("app.websocket.manager.websocket_manager.notify_game_start") as mock_notify:

            # 3. ACT: Llamar al endpoint /start usando el token del host
            # CORRECCIÓN: Usamos la ruta completa /games/start definida en GAME_START_URL
            response = client.post(GAME_START_URL, headers={"Authorization": f"Bearer {host_token}"})

            # 4. ASSERTIONS: Respuesta HTTP
            assert response.status_code == 200
            assert response.json() == {"message": "Game started successfully"}
            
            # 5. ASSERTIONS: Estado de la DB (Verificación E2E)
            updated_game = db_session.query(Game).filter(Game.id == game_id).first()
            assert updated_game is not None
            assert updated_game.status == "IN_PROGRESS"
            
            # 6. ASSERTIONS: WebSocket llamado
            mock_notify.assert_called_once()
            
            # Verificar la estructura de la notificación enviada (robustez)
            kwargs = mock_notify.call_args[1]
            assert kwargs['game_id'] == game_id
            assert kwargs['game_state']['status'] == "IN_PROGRESS"

    # ------------------------------------------------
    # Caso 2: Token inválido (Error en la decodificación JWT)
    # ------------------------------------------------
    def test_start_game_invalid_token(self, client: TestClient):
        
        # Mocking: Apuntamos a jwt.decode como es usado en app.game.endpoints
        with patch("app.game.endpoints.jwt.decode", side_effect=JWTError):
            # Act
            # CORRECCIÓN: Usamos la ruta completa /games/start definida en GAME_START_URL
            response = client.post(GAME_START_URL, headers={"Authorization": "Bearer bad_token"})

            # Assertions
            assert response.status_code == 401
            assert response.json()["detail"] == "Invalid token"

    # ------------------------------------------------
    # Caso 3: Fallo de negocio (Jugador no es el host)
    # ------------------------------------------------
    def test_start_game_not_host_fails(self, client: TestClient, db_session: Session, game_in_db: Game):
        
        # 1. SETUP: Crear Host (Alice)
        client.post(
            "/player/",
            json={"name": "AliceHost", "avatar_id": 1, "birthday": "2000-01-01"},
            params={"game_id": game_in_db.id}
        )
        
        # 2. SETUP: Crear un segundo jugador (Bob - el que intentará iniciar el juego)
        response_player_bob = client.post(
            "/player/",
            json={"name": "BobPlayer", "avatar_id": 2, "birthday": "2000-02-02"},
            params={"game_id": game_in_db.id}
        )

        bob_response_data = response_player_bob.json()
        bob_id = bob_response_data["player"][1]["id"] 
        bob_token = bob_response_data["token"]
        game_id = game_in_db.id

        # 3. Mocking de Dependencias (solo Auth y WS)
        bob_payload = {"sub": str(bob_id), "game_id": game_id}

        # Mocking: Apuntamos a la función/método tal como es importado y USADO en app.game.endpoints
        with patch("app.game.endpoints.jwt.decode", return_value=bob_payload), \
             patch("app.websocket.manager.websocket_manager.notify_game_start") as mock_notify:

            # 4. ACT: Llamar al endpoint /start usando el token de Bob
            # CORRECCIÓN: Usamos la ruta completa /games/start definida en GAME_START_URL
            response = client.post(GAME_START_URL, headers={"Authorization": f"Bearer {bob_token}"})

            # 5. ASSERTIONS
            assert response.status_code == 403
            assert "Only the host can start the game" in response.json()["detail"] 

            # Verificar que el estado de la partida NO cambió
            updated_game = db_session.query(Game).filter(Game.id == game_id).first()
            assert updated_game.status == "CREATED"
            
            # Verificar que NO se envió la notificación por WebSocket
            mock_notify.assert_not_called()

    # ------------------------------------------------
    # Caso 4: Intentar iniciar una partida que ya está IN_PROGRESS
    # ------------------------------------------------
    def test_start_game_already_started_fails(self, client: TestClient, db_session: Session, in_progress_game_in_db: Game):
        
        game_id = in_progress_game_in_db.id
        host_id = in_progress_game_in_db.player[0].id 

        # jose_jwt se utiliza para crear un token de prueba válido
        host_token = jose_jwt.encode(
            {"sub": str(host_id), "game_id": game_id}, 
            SECRET_KEY, 
            algorithm=ALGORITHM
        )
        
        # Simular la decodificación JWT
        valid_payload = {"sub": str(host_id), "game_id": game_id}

        # Mocking: Apuntamos a jwt.decode como es usado en app.game.endpoints
        with patch("app.game.endpoints.jwt.decode", return_value=valid_payload):
            
            # ACT: El host intenta iniciar el juego de nuevo
            # CORRECCIÓN: Usamos la ruta completa /games/start definida en GAME_START_URL
            response = client.post(GAME_START_URL, headers={"Authorization": f"Bearer {host_token}"})

            # ASSERTIONS
            assert response.status_code == 409
            assert "already" in response.json()["detail"] or "progress" in response.json()["detail"]
            
            # Verificar que el estado en la DB sigue siendo IN_PROGRESS (no hay cambios)
            updated_game = db_session.query(Game).filter(Game.id == game_id).first()
            assert updated_game.status == "IN_PROGRESS"

    def test_game_not_found(self, client: TestClient, db_session: Session):
        # Setup: Crear un token con un game_id inexistente
        fake_game_id = 9999
        fake_player_id = 1
        fake_token = jose_jwt.encode(
            {"sub": str(fake_player_id), "game_id": fake_game_id}, 
            SECRET_KEY, 
            algorithm=ALGORITHM
        )

        valid_payload = {"sub": str(fake_player_id), "game_id": fake_game_id}

        # Mocking: Apuntamos a jwt.decode como es usado en app.game.endpoints
        with patch("app.game.endpoints.jwt.decode", return_value=valid_payload):
            # Act
            # CORRECCIÓN: Usamos la ruta completa /games/start definida en GAME_START_URL
            response = client.post(GAME_START_URL, headers={"Authorization": f"Bearer {fake_token}"})

            # Assertions
            assert response.status_code == 404
            assert "Game not found" in response.json()["detail"]
            
    def test_player_not_in_game(self, client: TestClient, db_session: Session, game_in_db: Game):
        # Setup: Crear un token con un player_id que no pertenece al juego
        game_id = game_in_db.id
        fake_player_id = 9999  # ID de jugador que no existe en este juego
        fake_token = jose_jwt.encode(
            {"sub": str(fake_player_id), "game_id": game_id}, 
            SECRET_KEY, 
            algorithm=ALGORITHM
        )

        valid_payload = {"sub": str(fake_player_id), "game_id": game_id}

        # Mocking: Apuntamos a jwt.decode como es usado en app.game.endpoints
        with patch("app.game.endpoints.jwt.decode", return_value=valid_payload):
            # Act
            # CORRECCIÓN: Usamos la ruta completa /games/start definida en GAME_START_URL
            response = client.post(GAME_START_URL, headers={"Authorization": f"Bearer {fake_token}"})

            # Assertions
            assert response.status_code == 404
            assert "Player not found in this game" in response.json()["detail"]         

    def test_create_deck_endpoint_creates_and_distribute_card(
        self, client: TestClient, db_session
     ):
        """
        Verifica que al iniciar el juego:
        - Se crean las cartas correctamente
        - Se reparten 6 por jugador
        - Se pueden consultar las cartas por el endpoint /cards/{game_id}
        """
        # --- Crear partida ---
        response_game = client.post("/games/", json={"name": "Card Test Game", "max_players": 4})
        assert response_game.status_code == 201
        game_in_db = db_session.query(Game).filter(Game.name == "Card Test Game").first()
        assert game_in_db is not None
        
        # ---  Crear jugadores ---
        players = []
        for i in range(3):
            response = client.post(
                "/player/",
                json={"name": f"Player{i+1}", "avatar_id": i, "birthday": "2000-01-01"},
                params={"game_id": game_in_db.id}
            )
            assert response.status_code == 201
            data = response.json()
            players.append(data["player"][i])

        host_id = players[0]["id"]
        game_id = game_in_db.id

        # ---  Crear token del host ---
        host_token = jose_jwt.encode(
            {"sub": str(host_id), "game_id": game_id},
            SECRET_KEY,
            algorithm=ALGORITHM
        )

        valid_payload = {"sub": str(host_id), "game_id": game_id}

        # ---  Mock WS ---
        with patch("app.game.endpoints.jwt.decode", return_value=valid_payload), \
             patch("app.websocket.manager.websocket_manager.notify_game_start") as mock_notify:

            # --- 4️⃣ Iniciar el juego ---
            response = client.post(GAME_START_URL, headers={"Authorization": f"Bearer {host_token}"})
            assert response.status_code == 200
            assert response.json()["message"] == "Game started successfully"

        # ---  Verificar en DB ---
        cards = db_session.query(Card).filter(Card.game_id == game_id).all()
        assert len(cards) == FULL_DECK_SIZE + len(players) * 3

        # ---  Verificar distribución ---
        # Cada jugador debe tener exactamente 6 cartas en mano
        for player in game_in_db.player:
            hand_cards = [c for c in cards if c.player_id == player.id and c.ubication == "HAND"]
            assert len(hand_cards) == CARDS_PER_PLAYER
            # Una de las cartas debe ser "Not so fast..."
            assert any(c.name == "Not so fast..." for c in hand_cards)

        # --- Verificar que el resto esté en DECK ---
        deck_cards = [c for c in cards if c.ubication == "DECK"]
        draft_cards = [c for c in cards if c.ubication == "DRAFT"]

        # Nuevo total esperado (resta también las del draft)
        expected_deck_count = FULL_DECK_SIZE - CARDS_PER_PLAYER * len(players) - len(draft_cards)
        assert len(deck_cards) == expected_deck_count

        # Verificar que hay 3 cartas en el draft
        assert len(draft_cards) == 3

        # --- Verificar que todas las cartas pertenecen a este juego ---
        assert all(c.game_id == game_id for c in cards)

def test_get_card_draft_returns_correct_format(client: TestClient, db_session: Session, game_in_db: Game):

    response_player = client.post(
        "/player/",
        json={"name": "HostPlayer", "avatar_id": 1, "birthday": "2000-01-01"},
        params={"game_id": game_in_db.id}
    )
    player_data = response_player.json()
    host_id = player_data["player"][0]["id"]
    host_token = player_data["token"]

    from app.card.models import Card

    for i in range(3):
        draft_card = Card(
            name=f"DraftCard{i+1}",
            type="REGULAR",  
            game_id=game_in_db.id,
            ubication="DRAFT",
            is_visible=True  
        )
        db_session.add(draft_card)

    db_session.commit()

    response = client.get("/games/card-draft", headers={"Authorization": f"Bearer {host_token}"})
    assert response.status_code == 200

    data = response.json()
    assert "card_draft" in data
    assert len(data["card_draft"]) == 3
    assert all("id" in c and "name" in c for c in data["card_draft"])

CARD_DRAFT_URL = "/games/card-draft"

def test_get_card_draft_invalid_token(client):
    with patch("app.game.endpoints.jwt.decode", side_effect=JWTError):
        res = client.get(CARD_DRAFT_URL, headers={"Authorization": "Bearer badtoken"})
        assert res.status_code == 401
        assert res.json()["detail"] == "Invalid token"


def test_get_card_draft_service_exception(client):
    fake_payload = {"game_id": 1}
    with patch("app.game.endpoints.jwt.decode", return_value=fake_payload), \
         patch("app.game.endpoints.CardService.get_draft_cards", side_effect=Exception("DB down")):
        res = client.get(CARD_DRAFT_URL, headers={"Authorization": "Bearer faketoken"})
        assert res.status_code == 500
        assert "Error retrieving draft cards" in res.json()["detail"]
