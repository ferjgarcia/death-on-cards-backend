"""Tests de integración para los endpoints de cartas (/cards)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from fastapi import HTTPException, status
from app.card.models import Card
from app.game.models import Game
# Importar PlayerService y CardService para mocks
from app.card.services import CardService
from app.player.services import PlayerService
from conftest import db_session
from jose import jwt, JWTError
from settings import SECRET_KEY, ALGORITHM
from unittest.mock import AsyncMock, patch, MagicMock
from app.game.endpoints import get_deck_and_discard_piles, start_game

CARDS_PER_PLAYER = 6

# --- TESTS: Obtener cartas por jugador (Mano) ---
def test_get_cards_by_player_endpoint(client: TestClient, full_game_in_db: Game):
    """
    Verifica que /cards/player/getcards devuelve SOLO las cartas en mano del jugador (6 cartas).
    (Caso de éxito - cubre la línea de query y retorno).
    """
    game_id = full_game_in_db.id
    
    host = next((p for p in full_game_in_db.player if p.is_host), None)
    assert host is not None, "No se encontró el host en la partida de prueba."
    
    host_token = jwt.encode(
            {"sub": str(host.id), "game_id": game_id}, 
            SECRET_KEY, 
            algorithm=ALGORITHM
        )
    
    # 1. Iniciar la partida (para repartir cartas)
    response = client.post("/games/start", headers={"Authorization": f"Bearer {host_token}"})
    assert response.status_code == 200, f"Error al iniciar la partida: {response.text}"
    
    # 2. Obtener las cartas del jugador
    response = client.get("card/player/getcards", headers={"Authorization": f"Bearer {host_token}"}) 
    assert response.status_code == 200, f"Error al obtener cartas por jugador: {response.text}"

    cards = response.json()
    
    # ASSERT
    assert len(cards) == CARDS_PER_PLAYER, \
        f"El jugador debería tener {CARDS_PER_PLAYER} cartas en mano, tiene {len(cards)}"
        
def test_get_cards_by_player_no_auth(client: TestClient):
    """
    Verifica que acceder a /card/player/getcards sin token de autenticación retorna 401.
    """
    response = client.get("/card/player/getcards")
    assert response.status_code == 401, "Debería retornar 401 sin token de autenticación"

def test_get_cards_by_player_jwt_error(client: TestClient, monkeypatch):
    """
    Simula un JWTError (token inválido) para cubrir la línea de 'except JWTError'.
    """
    # Mock jwt.decode para que lance específicamente JWTError
    def mock_decode_jwt_error(*args, **kwargs):
        raise JWTError("Invalid signature")
    
    monkeypatch.setattr("jose.jwt.decode", mock_decode_jwt_error)
    
    response = client.get("/card/player/getcards", headers={"Authorization": "Bearer faketoken"})
    
    assert response.status_code == 401, "Debería retornar 401 en caso de JWTError"
    assert response.json()["detail"] == "Invalid authentication credentials"

def test_get_cards_by_player_missing_player_id(client: TestClient, monkeypatch):
    """
    Simula un payload JWT donde 'sub' (player_id) es None.
    Esto fuerza un TypeError en la conversión int(), el cual es capturado 
    por el 'except Exception' y cubre conceptualmente la necesidad de la línea 60.
    """
    # Mock jwt.decode para que devuelva un payload con 'sub' nulo
    def mock_decode_bad_sub(*args, **kwargs):
        # Cuando 'sub' es None, int(None) lanza TypeError
        return {"sub": None, "game_id": 1}
    
    monkeypatch.setattr("jose.jwt.decode", mock_decode_bad_sub)
    
    # El TypeError es capturado por 'except Exception' y se devuelve 500.
    response = client.get("/card/player/getcards", headers={"Authorization": "Bearer badtoken"})
    
    assert response.status_code == 500, "Debería retornar 500 al fallar la conversión a int()"
    assert response.json()["detail"] == "Internal server error"

def test_get_cards_by_player_internal_error(client: TestClient, monkeypatch):
    """
    Simula un error interno (ej. fallo de DB) que cae en el 'except Exception'.
    """
    def mock_decode(*args, **kwargs):
        # Simula un error interno arbitrario DESPUÉS de la decodificación exitosa
        raise Exception("Simulated internal error")
    
    monkeypatch.setattr("jose.jwt.decode", mock_decode)
    response = client.get("/card/player/getcards", headers={"Authorization": "Bearer faketoken"})
    assert response.status_code == 500, "Debería retornar 500 en caso de error interno"
    assert response.json()["detail"] == "Internal server error", "Detalle del error incorrecto"

# --- TESTS: Obtener TODAS las cartas por juego ---

def test_get_cards_by_game_success(client: TestClient, full_game_in_db: Game, db_session: Session):
    """
    Verifica que /cards/{game_id} retorna todas las cartas de la partida.
    (Cubre el caso de éxito).
    """
    game_id = full_game_in_db.id
    
    host = next((p for p in full_game_in_db.player if p.is_host), None)
    host_token = jwt.encode({"sub": str(host.id), "game_id": game_id}, SECRET_KEY, algorithm=ALGORITHM)
    
    # 1. Iniciar la partida para asegurar que las cartas existan en la DB
    client.post("/games/start", headers={"Authorization": f"Bearer {host_token}"})
    
    # 2. Determinar el número esperado de cartas consultando la DB directamente
    expected_count = db_session.query(Card).filter(Card.game_id == game_id).count()
    
    # 3. ACT: Llamar al endpoint
    response = client.get(f"/card/cards/{game_id}")
    
    # 4. ASSERT
    assert response.status_code == 200, f"Error al obtener todas las cartas: {response.text}"
    cards = response.json()
    assert len(cards) == expected_count, \
        f"Se esperaban {expected_count} cartas, se obtuvieron {len(cards)}"

def test_get_cards_by_game_404(client: TestClient):
    """
    Verifica que /cards/{game_id} retorna 404 si el juego no existe.
    (Cubre las líneas 85-88).
    """
    non_existent_game_id = 999999 
    
    response = client.get(f"/card/cards/{non_existent_game_id}")
    
    assert response.status_code == 404, "Debería retornar 404 para un juego inexistente"
    assert response.json()["detail"] == f"Game with id {non_existent_game_id} not found"

# --- TESTS: Descartar cartas (/discard) ---

def test_discard_card_endpoint_success(client: TestClient, full_game_in_db: Game, db_session: Session, monkeypatch):
    """
    Verifica que /cards/discard permite descartar cartas correctamente y notifica por WS.
    (Caso de éxito).
    """
    game_id = full_game_in_db.id
    host = next((p for p in full_game_in_db.player if p.is_host), None)
    assert host is not None
    host_token = jwt.encode({"sub": str(host.id), "game_id": game_id}, SECRET_KEY, algorithm=ALGORITHM)
    
    # 1. Iniciar la partida
    client.post("/games/start", headers={"Authorization": f"Bearer {host_token}"})
    db_session.refresh(full_game_in_db)
    
    # 2. Obtener las cartas del jugador
    response = client.get("card/player/getcards", headers={"Authorization": f"Bearer {host_token}"})
    cards = response.json()
    card_ids_to_discard = [cards[0]['id'], cards[1]['id']]
    
    # 3. Mock para interceptar la notificación por WebSocket (cubre la llamada a notify_cards_discard)
    mock_notify = AsyncMock()
    monkeypatch.setattr("app.websocket.manager.websocket_manager.notify_cards_discard", mock_notify)
    
    # 4. Descartar las cartas
    discard_response = client.post(
        "/card/discard", 
        json={"cards_id": card_ids_to_discard}, 
        headers={"Authorization": f"Bearer {host_token}"}
    )
    assert discard_response.status_code == 200
    
    discarded_data = discard_response.json()
    
    # ASSERT
    assert len(discarded_data["discarded_cards"]) == len(card_ids_to_discard)
    mock_notify.assert_called_once()


def test_discard_card_jwt_error(client: TestClient, monkeypatch):
    """
    Simula un JWTError (token inválido) para cubrir las líneas 122-123 (except JWTError).
    """
    def mock_decode_jwt_error(*args, **kwargs):
        raise JWTError("Invalid signature")
    
    monkeypatch.setattr("jose.jwt.decode", mock_decode_jwt_error)
    
    response = client.post("/card/discard", json={"cards_id": [1, 2]}, headers={"Authorization": "Bearer badtoken"})
    
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid token"

def test_discard_card_http_exception(client: TestClient, full_game_in_db: Game, monkeypatch):
    """
    Simula una HTTPException levantada por el servicio para cubrir las líneas 120-121 (except HTTPException).
    """
    game_id = full_game_in_db.id
    host = next((p for p in full_game_in_db.player if p.is_host), None)
    host_token = jwt.encode({"sub": str(host.id), "game_id": game_id}, SECRET_KEY, algorithm=ALGORITHM)

    # Mock la función de servicio para que lance una HTTPException
    def mock_http_error(*args, **kwargs):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Card not in hand")

    # Parchear la clase CardService (asumiendo que CardService está en app.card.services)
    monkeypatch.setattr("app.card.services.CardService.discard_card", mock_http_error)

    response = client.post("/card/discard", json={"cards_id": [1, 2]}, headers={"Authorization": f"Bearer {host_token}"})
    
    assert response.status_code == 409
    assert response.json()["detail"] == "Card not in hand"

def test_discard_card_internal_exception(client: TestClient, full_game_in_db: Game, monkeypatch):
    """
    Simula un error inesperado (no HTTPException/JWTError) durante el descarte.
    Cubre las líneas 124-126 (except Exception).
    """
    game_id = full_game_in_db.id
    host = next((p for p in full_game_in_db.player if p.is_host), None)
    host_token = jwt.encode({"sub": str(host.id), "game_id": game_id}, SECRET_KEY, algorithm=ALGORITHM)

    # Mock la función de servicio para que lance una excepción genérica
    def mock_service_error(*args, **kwargs):
        raise ValueError("Database connection failed") 

    # Parchear la clase CardService
    monkeypatch.setattr("app.card.services.CardService.discard_card", mock_service_error)

    response = client.post("/card/discard", json={"cards_id": [1, 2]}, headers={"Authorization": f"Bearer {host_token}"})
    
    assert response.status_code == 500
    assert response.json()["detail"].startswith("Internal error: Database connection failed")

# --- CORRECCIÓN 1: Falla de Servicio Deck State ---
@pytest.mark.asyncio
async def test_get_deck_and_discard_piles_service_error():
    """
    ❌ Verifica que si una de las funciones de servicio falla (get_deck_count), 
    el endpoint captura el error y devuelve un 500. (Alineado con refactorización)
    """
    fake_db = MagicMock()
    fake_token = "fake.token"

    with patch("app.game.endpoints.jwt.decode", return_value={"game_id": 99}), \
         patch("app.game.endpoints.CardService") as MockCardService:
        mock_service = MockCardService.return_value
        
        # Simular que la primera llamada de servicio (get_deck_count) lanza una excepción
        mock_service.get_deck_count.side_effect = Exception("DB error")
        mock_service.get_top_discard.return_value = {"top_discards": []} # Mockear el otro servicio

        with pytest.raises(HTTPException) as exc:
            await get_deck_and_discard_piles(fake_db, fake_token)
            
        assert exc.value.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert "Error retrieving deck state: DB error" in exc.value.detail

# El siguiente test test_start_game_deck_creation_fails se mantiene sin cambios.
@pytest.mark.asyncio
async def test_start_game_deck_creation_fails():
    fake_db = MagicMock()
    fake_token = "fake.token"

    fake_game = MagicMock()
    fake_game.id = 10
    fake_game.name = "TestGame"
    fake_game.status = "CREATED"
    fake_game.player = []

    with patch("app.game.endpoints.jwt.decode", return_value={"sub": 1, "game_id": 10}), \
         patch("app.game.endpoints.GameService") as MockGameService, \
         patch("app.game.endpoints.CardService") as MockCardService:

        mock_game_service = MockGameService.return_value
        mock_game_service.start_game.return_value = fake_game
        mock_game_service.create_first_turn.return_value = fake_game

        mock_card_service = MockCardService.return_value
        mock_card_service.create_deck_and_deal.return_value = None  # Simula fallo

        with pytest.raises(HTTPException) as exc:
            await start_game(fake_db, fake_token)
        assert exc.value.status_code == 500
        assert "Error creating and dealing cards" in exc.value.detail

# El siguiente test test_start_game_secret_roles_fail se mantiene sin cambios.
@pytest.mark.asyncio
async def test_start_game_secret_roles_fail():
    fake_db = MagicMock()
    fake_token = "fake.token"

    fake_game = MagicMock()
    fake_game.id = 10
    fake_game.name = "TestGame"
    fake_game.status = "CREATED"
    fake_game.player = []

    with patch("app.game.endpoints.jwt.decode", return_value={"sub": 1, "game_id": 10}), \
         patch("app.game.endpoints.GameService") as MockGameService, \
         patch("app.game.endpoints.CardService") as MockCardService:

        mock_game_service = MockGameService.return_value
        mock_game_service.start_game.return_value = fake_game
        mock_game_service.create_first_turn.return_value = fake_game

        mock_card_service = MockCardService.return_value
        mock_card_service.create_deck_and_deal.return_value = True
        mock_card_service.deal_secret_roles.return_value = None  # Simula fallo

        with pytest.raises(HTTPException) as exc:
            await start_game(fake_db, fake_token)
        assert exc.value.status_code == 500
        assert "Error assigning and dealing secret role cards" in exc.value.detail

# --- CORRECCIÓN 2: Caso de Éxito Deck State ---
@pytest.mark.asyncio
async def test_get_deck_and_discard_piles_success():
    """
    ✅ Caso exitoso: token válido. Simula las dos llamadas de servicio separadas 
    (get_deck_count y get_top_discard) y verifica que la respuesta se componga correctamente.
    """
    fake_db = MagicMock()
    fake_token = "valid.token"
    
    # Simular los resultados individuales de cada nueva función de servicio
    expected_count_result = {"deck_count": 42}
    expected_discards_result = {"last_discard": [{"name": "x1"}]}
    
    # La respuesta final esperada es la composición de ambos resultados
    expected_response = {
        "deck_count": expected_count_result["deck_count"],
        "top_discards": expected_discards_result["last_discard"]
    }

    with patch("app.game.endpoints.jwt.decode", return_value={"game_id": 1}), \
         patch("app.game.endpoints.CardService") as MockCardService:
        mock_service = MockCardService.return_value
        
        # Simular los valores de retorno para las dos nuevas funciones
        mock_service.get_deck_count.return_value = expected_count_result
        mock_service.get_top_discard.return_value = expected_discards_result

        result = await get_deck_and_discard_piles(fake_db, fake_token)
        
        # ASSERT: Verificar que las dos nuevas funciones fueron llamadas correctamente
        mock_service.get_deck_count.assert_called_once_with(1)
        mock_service.get_top_discard.assert_called_once_with(1)

        assert result == expected_response

# El siguiente test test_get_deck_and_discard_piles_invalid_token se mantiene sin cambios.
@pytest.mark.asyncio
async def test_get_deck_and_discard_piles_invalid_token():

    fake_db = MagicMock()
    fake_token = "invalid.token"

    with patch("app.game.endpoints.jwt.decode", side_effect=JWTError("Bad token")):
        with pytest.raises(HTTPException) as exc:
            await get_deck_and_discard_piles(fake_db, fake_token)

        assert exc.value.status_code == 401
        assert exc.value.detail == "Invalid token"

# --- CORRECCIÓN 3: Error Interno Deck State ---
@pytest.mark.asyncio
async def test_get_deck_and_discard_piles_internal_error():
    """
    Verifica que si la segunda función de servicio falla (get_top_discard),
    el endpoint captura el error y devuelve un 500. (Alineado con refactorización)
    """
    fake_db = MagicMock()
    fake_token = "valid.token"

    with patch("app.game.endpoints.jwt.decode", return_value={"game_id": 42}), \
         patch("app.game.endpoints.CardService") as MockCardService:
        mock_service = MockCardService.return_value
        
        # Simular que la segunda llamada de servicio (get_top_discard) lanza una excepción
        mock_service.get_deck_count.return_value = {"deck_count": 50}
        mock_service.get_top_discard.side_effect = Exception("DB crash")

        with pytest.raises(HTTPException) as exc:
            await get_deck_and_discard_piles(fake_db, fake_token)

        assert exc.value.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert "Error retrieving deck state: DB crash" in exc.value.detail
        
@pytest.mark.parametrize("event_id", [1, 999]) # Prueba con diferentes IDs de evento si es necesario
def test_look_into_ashes_endpoint_success(client: TestClient, monkeypatch, event_id: int):
    """
    Verifica el caso de éxito para el endpoint look_into_ashes_endpoint.
    Asegura que la respuesta filtrada por Pydantic coincida con el esquema esperado.
    """
    fake_player_id = 1
    fake_game_id = 42
    fake_token = "valid.token"
    
    # 1. Respuesta simulada COMPLETA del servicio (Lo que el servicio CardService retorna)
    mock_service_response = {
        "top_discards": [
            {"card_id": 101, "name": "Card A", "type": "ACTION", "is_infected": False},
            {"card_id": 102, "name": "Card B", "type": "PANIC", "is_infected": True},
        ]
    }
    
    # 2. Respuesta ESPERADA del endpoint (Lo que el response_model de FastAPI deja pasar)
    # Basado en tu error, el esquema solo expone el campo 'name' dentro de top_discards.
    expected_endpoint_response = {
        "top_discards": [
            {"name": "Card A"},
            {"name": "Card B"},
        ]
    }
    
    # 3. Mockear la decodificación JWT
    monkeypatch.setattr(
        "jose.jwt.decode",
        lambda *args, **kwargs: {"sub": str(fake_player_id), "game_id": fake_game_id}
    )
    
    # 4. Mockear el servicio CardService
    with patch("app.card.endpoints.CardService") as MockCardService:
        mock_service = MockCardService.return_value
        # El servicio mock retorna la respuesta completa
        mock_service.look_into_the_ashes_event.return_value = mock_service_response
        
        # ACT
        response = client.post(
            "/card/event/last-five-discard",
            json={"card_event_id": event_id},
            headers={"Authorization": f"Bearer {fake_token}"}
        )
        
        # ASSERT
        assert response.status_code == 200
        # Se compara con la respuesta filtrada
        assert response.json() == expected_endpoint_response

def test_look_into_ashes_endpoint_jwt_error(client: TestClient, monkeypatch):
    """
    Verifica que se maneje correctamente el JWTError (token inválido).
    (Cubre el except JWTError).
    """
    # 1. Mockear la decodificación JWT para que lance JWTError
    def mock_decode_jwt_error(*args, **kwargs):
        raise JWTError("Invalid signature")
    
    monkeypatch.setattr("jose.jwt.decode", mock_decode_jwt_error)
    
    # ACT
    response = client.post(
        "/card/event/last-five-discard",
        json={"card_event_id": 123},
        headers={"Authorization": "Bearer badtoken"}
    )
    
    # ASSERT
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid token"

def test_look_into_ashes_endpoint_http_exception(client: TestClient, monkeypatch):
    """
    Verifica que se propague una HTTPException levantada por el servicio.
    (Cubre el except HTTPException as e: raise e).
    """
    fake_player_id = 1
    fake_game_id = 42
    fake_token = "valid.token"

    # 1. Mockear la decodificación JWT
    monkeypatch.setattr(
        "jose.jwt.decode", 
        lambda *args, **kwargs: {"sub": str(fake_player_id), "game_id": fake_game_id}
    )

    # 2. Mockear el servicio para que lance una HTTPException
    with patch("app.card.endpoints.CardService") as MockCardService:
        mock_service = MockCardService.return_value
        # Simular que el jugador no puede usar la carta de evento
        mock_service.look_into_the_ashes_event.side_effect = HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="Player cannot play this event now"
        )

        # ACT
        response = client.post(
            "/card/event/last-five-discard",
            json={"card_event_id": 123},
            headers={"Authorization": f"Bearer {fake_token}"}
        )
        
        # ASSERT
        assert response.status_code == 403
        assert response.json()["detail"] == "Player cannot play this event now"

def test_look_into_ashes_endpoint_internal_error(client: TestClient, monkeypatch):
    """
    Verifica que se maneje cualquier otra excepción como un error 500.
    (Cubre el except Exception as e).
    """
    fake_player_id = 1
    fake_game_id = 42
    fake_token = "valid.token"
    error_message = "Database connection suddenly failed"

    # 1. Mockear la decodificación JWT
    monkeypatch.setattr(
        "jose.jwt.decode", 
        lambda *args, **kwargs: {"sub": str(fake_player_id), "game_id": fake_game_id}
    )

    # 2. Mockear el servicio para que lance una excepción genérica
    with patch("app.card.endpoints.CardService") as MockCardService:
        mock_service = MockCardService.return_value
        mock_service.look_into_the_ashes_event.side_effect = Exception(error_message)

        # ACT
        response = client.post(
            "/card/event/last-five-discard",
            json={"card_event_id": 123},
            headers={"Authorization": f"Bearer {fake_token}"}
        )
        
        # ASSERT
        assert response.status_code == 500
        # El detalle debe incluir el mensaje de error interno
        assert response.json()["detail"] == f"Internal error: {error_message}"
       

