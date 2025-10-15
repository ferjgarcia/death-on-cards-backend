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

# --- CONSTANTES DE PRUEBA (del service) ---
# Usaremos 'Miss Marple' (3 cartas) y 'Tommy Beresford' (2 cartas) para las pruebas
CARD_NAME_3_COUNT = "Miss Marple"
CARD_NAME_2_COUNT = "Tommy Beresford"
INVALID_CARD_NAME = "Invalid Card"

# --- UTILIDAD: Crear cartas en la mano del jugador para la prueba ---
def setup_player_hand_for_set(db: Session, player: Player, card_name: str, count: int) -> list[int]:
    """Crea y asigna las cartas necesarias para que el jugador pueda jugar un conjunto."""
    card_ids = []
    # Eliminar cartas existentes para limpieza
    db.query(Card).filter(Card.player_id == player.id, Card.ubication == "HAND").delete()
    
    # Crear las cartas con el nombre y ubicación correctos
    for i in range(count):
        new_card = Card(
            game_id=player.game_id, 
            player_id=player.id, 
            name=card_name, 
            type="DETECTIVE", # Asumimos 'Detective' para estos nombres
            ubication="HAND",
            is_visible=False
        )
        db.add(new_card)
        db.flush() # Para obtener el ID
        card_ids.append(new_card.id)
    
    db.commit()
    return card_ids

# ==============================================================================
# 🌟 CASO DE ÉXITO 🌟
# ==============================================================================

@pytest.mark.asyncio
async def test_play_set_success(client: TestClient, full_game_in_db: Game, db_session: Session, monkeypatch):
    """
    Verifica que /card/set permite jugar un conjunto válido (ej. 3 Miss Marple)
    y que se realiza la notificación por WS.
    """
    game_id = full_game_in_db.id
    host = next((p for p in full_game_in_db.player if p.is_host), None)
    
    # 1. Preparación de la partida (Host es el turno actual)
    host_token = jwt.encode({"sub": str(host.id), "game_id": game_id}, SECRET_KEY, algorithm=ALGORITHM)
    full_game_in_db.current_turn = host.id 
    db_session.commit()
    
    # 2. Crear las cartas necesarias en la mano del Host
    card_ids_to_play = setup_player_hand_for_set(db_session, host, CARD_NAME_3_COUNT, 3)
    
    # 3. Mock para la notificación WS y PlayerService
    mock_notify = AsyncMock()
    monkeypatch.setattr("app.card.endpoints.websocket_manager.notify_play_set", mock_notify)
    # Mock para PlayerService.get_info_player (solo necesitamos el nombre)
    with patch("app.card.endpoints.PlayerService") as MockPlayerService:
        mock_player_service = MockPlayerService.return_value
        mock_player_service.get_info_player.return_value = MagicMock()
        mock_player_service.get_info_player.return_value.name = host.name
    
        # 4. ACT: Jugar el conjunto
        response = client.post(
            "/card/set", 
            json={"cards_id": card_ids_to_play}, 
            headers={"Authorization": f"Bearer {host_token}"}
        )

        # 5. ASSERT
        assert response.status_code == 200, f"Fallo al jugar el conjunto: {response.text}"
        
        played_set = response.json()
        played_cards_list = played_set["Cards"] 
        print(response.json())
        assert len(played_cards_list) == 3
        assert played_cards_list[0]["ubication"] == "SET"
        assert played_cards_list[0]["is_visible"] is True
        
        # Verificar notificación
        mock_notify.assert_called_once_with(game_id, host.id, host.name, 3)
        
        # Verificar estado en DB
        for card_id in card_ids_to_play:
            card_in_db = db_session.get(Card, card_id)
            assert card_in_db.ubication == "SET"
            
# ==============================================================================
# ❌ CASOS DE FALLO DE NEGOCIO (Lógica de CardService) ❌
# ==============================================================================

def test_play_set_not_your_turn(client: TestClient, full_game_in_db: Game, db_session: Session):
    """Verifica que no se puede jugar si no es el turno del jugador."""
    game_id = full_game_in_db.id
    host = next((p for p in full_game_in_db.player if p.is_host), None)
    other_player = next((p for p in full_game_in_db.player if not p.is_host), None)
    
    # Establecer el turno para el OTRO jugador
    full_game_in_db.current_turn = other_player.id 
    db_session.commit()

    host_token = jwt.encode({"sub": str(host.id), "game_id": game_id}, SECRET_KEY, algorithm=ALGORITHM)
    
    response = client.post(
        "/card/set", 
        json={"cards_id": [1, 2, 3]}, 
        headers={"Authorization": f"Bearer {host_token}"}
    )
    
    assert response.status_code == 403
    assert response.json()["detail"] == "Not your turn"


def test_play_set_cards_not_in_hand(client: TestClient, full_game_in_db: Game, db_session: Session):
    """Verifica el fallo si una de las cartas no está en la mano del jugador."""
    game_id = full_game_in_db.id
    host = next((p for p in full_game_in_db.player if p.is_host), None)
    
    host_token = jwt.encode({"sub": str(host.id), "game_id": game_id}, SECRET_KEY, algorithm=ALGORITHM)
    full_game_in_db.current_turn = host.id 
    db_session.commit()
    
    # 1. Crear 2 cartas válidas y una inexistente (o de otro lugar)
    card_ids_to_play = setup_player_hand_for_set(db_session, host, CARD_NAME_3_COUNT, 2)
    card_ids_to_play.append(999999) # ID que no pertenece al jugador ni a su mano
    
    response = client.post(
        "/card/set", 
        json={"cards_id": card_ids_to_play}, 
        headers={"Authorization": f"Bearer {host_token}"}
    )
    
    assert response.status_code == 400
    assert response.json()["detail"] == "One or more cards not in your hand"


def test_play_set_cards_different_names(client: TestClient, full_game_in_db: Game, db_session: Session):
    """Verifica el fallo si las cartas seleccionadas no tienen el mismo nombre."""
    game_id = full_game_in_db.id
    host = next((p for p in full_game_in_db.player if p.is_host), None)
    
    host_token = jwt.encode({"sub": str(host.id), "game_id": game_id}, SECRET_KEY, algorithm=ALGORITHM)
    full_game_in_db.current_turn = host.id 
    db_session.commit()
    
    # 1. Crear dos cartas con nombres diferentes
    card_ids_to_play = setup_player_hand_for_set(db_session, host, CARD_NAME_3_COUNT, 1)
    card_ids_to_play.extend(setup_player_hand_for_set(db_session, host, CARD_NAME_2_COUNT, 1))
    
    response = client.post(
        "/card/set", 
        json={"cards_id": card_ids_to_play}, 
        headers={"Authorization": f"Bearer {host_token}"}
    )
    
    assert response.status_code == 400
    assert response.json()["detail"] == "The cards have to be all the same"

def test_play_set_invalid_count(client: TestClient, full_game_in_db: Game, db_session: Session):
    """Verifica el fallo si la cantidad de cartas es incorrecta para el nombre (ej. 2 Miss Marple)."""
    game_id = full_game_in_db.id
    host = next((p for p in full_game_in_db.player if p.is_host), None)
    
    host_token = jwt.encode({"sub": str(host.id), "game_id": game_id}, SECRET_KEY, algorithm=ALGORITHM)
    full_game_in_db.current_turn = host.id 
    db_session.commit()
    
    # 1. Crear 2 cartas de 'Miss Marple' (que requiere 3)
    card_ids_to_play = setup_player_hand_for_set(db_session, host, CARD_NAME_3_COUNT, 2)
    
    response = client.post(
        "/card/set", 
        json={"cards_id": card_ids_to_play}, 
        headers={"Authorization": f"Bearer {host_token}"}
    )
    
    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid count of cards"


# ==============================================================================
# 🛡️ CASOS DE FALLO DEL ENDPOINT (Excepciones del Router) 🛡️
# ==============================================================================

def test_play_set_jwt_error(client: TestClient, monkeypatch):
    """Verifica la gestión de un JWTError (token inválido)."""
    def mock_decode_jwt_error(*args, **kwargs):
        raise JWTError("Invalid signature")
    
    monkeypatch.setattr("jose.jwt.decode", mock_decode_jwt_error)
    
    response = client.post("/card/set", json={"cards_id": [1, 2]}, headers={"Authorization": "Bearer badtoken"})
    
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid token"

def test_play_set_internal_error(client: TestClient, full_game_in_db: Game, monkeypatch):
    """
    Verifica la gestión de un error inesperado (except Exception) durante el proceso.
    Cubre las líneas del logger y la excepción genérica 500.
    """
    game_id = full_game_in_db.id
    host = next((p for p in full_game_in_db.player if p.is_host), None)
    host_token = jwt.encode({"sub": str(host.id), "game_id": game_id}, SECRET_KEY, algorithm=ALGORITHM)

    # Mock la función de servicio para que lance una excepción genérica
    def mock_service_error(*args, **kwargs):
        raise RuntimeError("Unexpected DB issue during set creation") 

    # Parchear la clase CardService
    monkeypatch.setattr("app.card.services.CardService.play_set", mock_service_error)

    response = client.post("/card/set", json={"cards_id": [1, 2]}, headers={"Authorization": f"Bearer {host_token}"})
    
    assert response.status_code == 500
    assert response.json()["detail"].startswith("Internal error: Unexpected DB issue during set creation")



# def test_play_set_not_your_turn(client, game_with_cards_in_hand,mock_external_services):
#     """Prueba el error 403 cuando un jugador intenta jugar fuera de su turno."""
#     # 1. Setup
#     mock_jwt_decode, _ = mock_external_services
#     game_data = game_with_cards_in_hand
    
#     # Simulamos que es el jugador 2 (player2_id) quien hace la petición
#     mock_jwt_decode.return_value = {
#         "sub": str(game_data["player2_id"]), 
#         "game_id": game_data["game_id"]
#     }
    
#     # 2. Act
#     response = client.post(
#         "/set",
#         headers={"Authorization": "Bearer fake-token"},
#         json={"cards_id": [game_data["lanzallamas1_id"]]} # No importa la carta
#     )
    
#     # 3. Assert
#     assert response.status_code == 403
#     assert response.json()["detail"] == "Not your turn"

# def test_play_set_cards_not_same_name(client, game_with_cards_in_hand, mock_external_services):
#     """Prueba el error 400 si las cartas jugadas no son del mismo tipo."""
#     # 1. Setup
#     mock_jwt_decode, _ = mock_external_services
#     game_data = game_with_cards_in_hand
    
#     mock_jwt_decode.return_value = {
#         "sub": str(game_data["player1_id"]), 
#         "game_id": game_data["game_id"]
#     }
    
#     cards_to_play = [
#         game_data["lanzallamas1_id"],
#         game_data["whisky_id"] # Carta de nombre diferente
#     ]

#     # 2. Act
#     response = client.post(
#         "/set",
#         headers={"Authorization": "Bearer fake-token"},
#         json={"cards_id": cards_to_play}
#     )
    
#     # 3. Assert
#     assert response.status_code == 400
#     assert response.json()["detail"] == "The cards have to be all the same"

# def test_play_set_invalid_count_of_cards(client, game_with_cards_in_hand, mock_external_services):
#     """Prueba el error 400 si la cantidad de cartas no es la permitida."""
#     # 1. Setup
#     mock_jwt_decode, _ = mock_external_services
#     game_data = game_with_cards_in_hand
    
#     mock_jwt_decode.return_value = {
#         "sub": str(game_data["player1_id"]), 
#         "game_id": game_data["game_id"]
#     }

#     # Intentamos jugar solo 1 Lanzallamas, pero VALID_PLAY_MOCK requiere 2
#     cards_to_play = [game_data["lanzallamas1_id"]]

#     # 2. Act
#     response = client.post(
#         "/set",
#         headers={"Authorization": "Bearer fake-token"},
#         json={"cards_id": cards_to_play}
#     )
    
#     # 3. Assert
#     assert response.status_code == 400
#     assert response.json()["detail"] == "Invalid count of cards"









































































# import pytest
# from unittest.mock import MagicMock, patch, ANY
# from fastapi import HTTPException
# from jose import JWTError

# # Asumimos que tus clases y funciones están en estos módulos
# # Ajusta las importaciones según la estructura de tu proyecto
# from app.card.services import CardService
# from app.player.services import PlayerService
# from app.card.models import Card
# from app.game.models import Game
# from app.player.models import Player
# from api import card_router # Tu router de FastAPI
# from app.card.schemas import SetRequest, SetResponse # Tus schemas de Pydantic

# # --- Tests para la Lógica del Servicio (CardService.play_set) ---

# def test_play_set_success():
#     """Prueba el caso de éxito donde un jugador juega un set válido."""
#     # 1. Setup (Configuración del Mock)
#     mock_db = MagicMock()
    
#     # Mock de objetos de la base de datos
#     mock_game = Game(id=1, current_turn=1)
#     mock_player = Player(id=1, game_id=1, name="Test Player")
#     mock_cards = [
#         Card(id=10, name="Lanzallamas", player_id=1, ubication="HAND"),
#         Card(id=11, name="Lanzallamas", player_id=1, ubication="HAND"),
#     ]

#     # Configurar los retornos de las queries
#     mock_db.query(Game).filter().first.return_value = mock_game
#     mock_db.query(Player).filter().first.return_value = mock_player
#     mock_db.query(Card).filter().all.return_value = mock_cards

#     # Mock de la constante VALID_PLAY (ajusta según tu definición real)
#     with patch('app.card.services.VALID_PLAY', [{"name": "Lanzallamas", "count": 2}]):
#         card_service = CardService(mock_db)
        
#         # 2. Act (Ejecutar la función)
#         result = card_service.play_set(game_id=1, player_id=1, cards_id=[10, 11])

#         # 3. Assert (Verificar el resultado)
#         assert len(result) == 2
#         # Verificar que la ubicación de las cartas se cambió a "SET"
#         assert all(c.ubication == "SET" for c in result)
#         assert all(c.is_visible is True for c in result)
#         # Verificar que se llamó a commit para guardar los cambios
#         mock_db.commit.assert_called_once()

# def test_play_set_game_not_found():
#     """Prueba que se lanza un error 404 si el juego no existe."""
#     mock_db = MagicMock()
#     mock_db.query(Game).filter().first.return_value = None  # Simula que el juego no se encuentra

#     card_service = CardService(mock_db)

#     with pytest.raises(HTTPException) as exc_info:
#         card_service.play_set(game_id=99, player_id=1, cards_id=[10])
    
#     assert exc_info.value.status_code == 404
#     assert exc_info.value.detail == "Game not found"

# def test_play_set_not_player_turn():
#     """Prueba que se lanza un error 403 si no es el turno del jugador."""
#     mock_db = MagicMock()
#     mock_game = Game(id=1, current_turn=2) # El turno es del jugador 2
#     mock_player = Player(id=1, game_id=1)
    
#     mock_db.query(Game).filter().first.return_value = mock_game
#     mock_db.query(Player).filter().first.return_value = mock_player
    
#     card_service = CardService(mock_db)

#     with pytest.raises(HTTPException) as exc_info:
#         card_service.play_set(game_id=1, player_id=1, cards_id=[10])
        
#     assert exc_info.value.status_code == 403
#     assert exc_info.value.detail == "Not your turn"

# def test_play_set_card_not_in_hand():
#     """Prueba un error 400 si una de las cartas no está en la mano del jugador."""
#     mock_db = MagicMock()
#     mock_game = Game(id=1, current_turn=1)
#     mock_player = Player(id=1, game_id=1)
#     # El jugador solo tiene la carta 10, pero intenta jugar la 10 y la 99
#     mock_cards_in_hand = [Card(id=10, name="Card A", player_id=1, ubication="HAND")]

#     mock_db.query(Game).filter().first.return_value = mock_game
#     mock_db.query(Player).filter().first.return_value = mock_player
#     mock_db.query(Card).filter().all.return_value = mock_cards_in_hand
    
#     card_service = CardService(mock_db)
    
#     with pytest.raises(HTTPException) as exc_info:
#         card_service.play_set(game_id=1, player_id=1, cards_id=[10, 99])
        
#     assert exc_info.value.status_code == 400
#     assert exc_info.value.detail == "One or more cards not in your hand"

# def test_play_set_cards_not_same_name():
#     """Prueba un error 400 si las cartas jugadas no tienen el mismo nombre."""
#     mock_db = MagicMock()
#     mock_game = Game(id=1, current_turn=1)
#     mock_player = Player(id=1, game_id=1)
#     mock_cards = [
#         Card(id=10, name="Lanzallamas", player_id=1, ubication="HAND"),
#         Card(id=12, name="Whisky", player_id=1, ubication="HAND"),
#     ]

#     mock_db.query(Game).filter().first.return_value = mock_game
#     mock_db.query(Player).filter().first.return_value = mock_player
#     mock_db.query(Card).filter().all.return_value = mock_cards
    
#     card_service = CardService(mock_db)
    
#     with pytest.raises(HTTPException) as exc_info:
#         card_service.play_set(game_id=1, player_id=1, cards_id=[10, 12])
        
#     assert exc_info.value.status_code == 400
#     assert exc_info.value.detail == "The cards have to be all the same"

# def test_play_set_invalid_card_count():
#     """Prueba un error 400 si el número de cartas no es válido para esa jugada."""
#     mock_db = MagicMock()
#     mock_game = Game(id=1, current_turn=1)
#     mock_player = Player(id=1, game_id=1)
#     mock_cards = [Card(id=10, name="Lanzallamas", player_id=1, ubication="HAND")]

#     mock_db.query(Game).filter().first.return_value = mock_game
#     mock_db.query(Player).filter().first.return_value = mock_player
#     mock_db.query(Card).filter().all.return_value = mock_cards
    
#     # Asumimos que se necesitan 2 "Lanzallamas", pero el jugador solo envía 1
#     with patch('your_app.services.card_service.VALID_PLAY', [{"name": "Lanzallamas", "count": 2}]):
#         card_service = CardService(mock_db)

#         with pytest.raises(HTTPException) as exc_info:
#             card_service.play_set(game_id=1, player_id=1, cards_id=[10])
            
#         assert exc_info.value.status_code == 400
#         assert exc_info.value.detail == "Invalid count of cards"


# # --- Tests para el Endpoint de FastAPI ---
# # Se necesita un TestClient de FastAPI para probar el endpoint
# from fastapi.testclient import TestClient
# from your_app.main import app # Importa tu aplicación principal de FastAPI

# client = TestClient(app)

# # Mock de dependencias del endpoint
# @patch('your_app.api.endpoints.jwt.decode')
# @patch('your_app.api.endpoints.CardService')
# @patch('your_app.api.endpoints.PlayerService')
# @patch('your_app.api.endpoints.websocket_manager')
# def test_play_set_endpoint_success(mock_ws_manager, mock_player_service, mock_card_service, mock_jwt_decode):
#     """Prueba el endpoint /set en su caso de éxito."""
#     # 1. Setup
#     # Configurar el retorno del token decodificado
#     mock_jwt_decode.return_value = {"sub": "1", "game_id": 1}
    
#     # Configurar el mock del servicio de cartas
#     mock_card_service.return_value.play_set.return_value = [
#         Card(id=10, name="Test Card"), 
#         Card(id=11, name="Test Card")
#     ]
    
#     # Configurar el mock del servicio de jugador
#     mock_player_service.return_value.get_info_player.return_value = Player(name="Player 1")
    
#     # 2. Act
#     response = client.post(
#         "/set", # Ajusta la URL si tienes un prefijo en el router
#         headers={"Authorization": "Bearer fake_token"},
#         json={"cards_id": [10, 11]}
#     )
    
#     # 3. Assert
#     assert response.status_code == 200
#     # Verifica que los servicios fueron llamados con los argumentos correctos
#     mock_card_service.return_value.play_set.assert_called_once_with(1, 1, [10, 11])
#     mock_player_service.return_value.get_info_player.assert_called_once_with(1)
#     # Verifica que la notificación websocket fue enviada
#     mock_ws_manager.notify_play_set.assert_called_once_with(1, 1, "Player 1", 2)
    
#     # Verifica la respuesta JSON
#     response_data = response.json()
#     assert len(response_data) == 2


# @patch('your_app.api.endpoints.jwt.decode')
# def test_play_set_endpoint_invalid_token(mock_jwt_decode):
#     """Prueba que el endpoint devuelve 401 si el token es inválido."""
#     mock_jwt_decode.side_effect = JWTError("Invalid token")
    
#     response = client.post(
#         "/set",
#         headers={"Authorization": "Bearer invalid_token"},
#         json={"cards_id": [10, 11]}
#     )
    
#     assert response.status_code == 401
#     assert response.json() == {"detail": "Invalid token"}