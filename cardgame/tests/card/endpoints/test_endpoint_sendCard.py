import pytest
from jose import jwt, JWTError
from fastapi.testclient import TestClient
from app.card.models import Card
from app.player.models import Player
from settings import SECRET_KEY, ALGORITHM
from app.card.dtos import CardType
from unittest.mock import AsyncMock




def _make_token(player_id: int, game_id: int) -> str:
    """Genera un token JWT válido para los tests."""
    payload = {"sub": str(player_id), "game_id": game_id}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


# --- Caso 1: Éxito ---
def test_send_card_success(client: TestClient, full_game_in_db, db_session):
    game = full_game_in_db
    game_id = game.id
    sender = game.player[0]
    receiver = game.player[1]

    # Turno del sender
    game.current_turn = sender.id
    db_session.commit()

    # Crear carta en mano del sender
    card = Card(
        name="Poirot",
        type= "DETECTIVE",
        player_id=sender.id,
        ubication="HAND",
        game_id=game_id,
        is_visible = False
    )
    db_session.add(card)
    db_session.commit()

    token = _make_token(sender.id, game_id)

    response = client.post(
        "/card/event/send-card",
        json={"card_id": card.id, "target_player_id": receiver.id},
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200
    data = response.json()
    assert "sent_card" in data
    assert data["sent_card"]["id"] == card.id

    # Verificar que la carta cambió de dueño
    db_session.expire_all()
    updated_card = db_session.query(Card).filter_by(id=card.id).first()
    assert updated_card.player_id == receiver.id


# --- Caso 2: No es tu turno ---
def test_send_card_not_your_turn(client: TestClient, full_game_in_db, db_session):
    game = full_game_in_db
    game_id = game.id
    sender = game.player[0]
    receiver = game.player[1]

    # Turno de otro jugador
    game.current_turn = receiver.id
    db_session.commit()

    card = Card(
        name="Marple",
        type= "DETECTIVE",
        player_id=sender.id,
        ubication="HAND",
        game_id=game_id,
        is_visible = False
    )
    db_session.add(card)
    db_session.commit()

    token = _make_token(sender.id, game_id)

    response = client.post(
        "/card/event/send-card",
        json={"card_id": card.id, "target_player_id": receiver.id},
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Not your turn"


# --- Caso 3: Carta no en mano ---
def test_send_card_not_in_hand(client: TestClient, full_game_in_db, db_session):
    game = full_game_in_db
    game_id = game.id
    sender = game.player[0]
    receiver = game.player[1]

    game.current_turn = sender.id
    db_session.commit()

    # Carta fuera de la mano
    card = Card(
        name="Poirot",
        type= "DETECTIVE",
        player_id=sender.id,
        ubication="SECRET",
        game_id=game_id,
        is_visible = False
    )
    db_session.add(card)
    db_session.commit()

    token = _make_token(sender.id, game_id)

    response = client.post(
        "/card/event/send-card",
        json={"card_id": card.id, "target_player_id": receiver.id},
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 404
    assert "Card not found in your hand" in response.text


# --- Caso 4: Jugador destino no existe ---
def test_send_card_target_not_found(client: TestClient, full_game_in_db, db_session):
    game = full_game_in_db
    game_id = game.id
    sender = game.player[0]
    fake_player_id = 9999

    game.current_turn = sender.id
    db_session.commit()

    card = Card(
        name="Poirot",
        type= "DETECTIVE",
        player_id=sender.id,
        ubication="HAND",
        game_id=game_id,
        is_visible = False
    )
    db_session.add(card)
    db_session.commit()

    token = _make_token(sender.id, game_id)

    response = client.post(
        "/card/event/send-card",
        json={"card_id": card.id, "target_player_id": fake_player_id},
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 404
    assert "Target player not found" in response.text


# --- Caso 5: Token inválido ---
def test_send_card_invalid_token(client: TestClient, full_game_in_db, db_session):
    game = full_game_in_db
    game_id = game.id
    sender = game.player[0]
    receiver = game.player[1]

    game.current_turn = sender.id
    db_session.commit()

    card = Card(
        name="Poirot",
        type= "DETECTIVE",
        player_id=sender.id,
        ubication="HAND",
        game_id=game_id,
        is_visible = False
    )
    db_session.add(card)
    db_session.commit()

    invalid_token = "Bearer invalid.token.string"

    response = client.post(
        "/card/event/send-card",
        json={"card_id": card.id, "target_player_id": receiver.id},
        headers={"Authorization": invalid_token}
    )

    assert response.status_code == 401
    assert "Invalid token" in response.text
    
# --- Caso 6: Mock WS notificación ---
@pytest.mark.asyncio
async def test_send_card_triggers_websocket_notification(
    client, full_game_in_db, db_session, monkeypatch
):
    """
    Verifica que notify_card_sent() se llame con los parámetros correctos.
    """
    from app.websocket.manager import websocket_manager

    mock_notify = AsyncMock()
    monkeypatch.setattr(websocket_manager, "notify_card_sent", mock_notify)

    game = full_game_in_db
    game_id = game.id
    sender = game.player[0]
    receiver = game.player[1]

    game.current_turn = sender.id
    db_session.commit()

    card = Card(
        name="Watson",
        type="DETECTIVE",
        player_id=sender.id,
        ubication="HAND",
        game_id=game_id,
        is_visible=False
    )
    db_session.add(card)
    db_session.commit()

    token = _make_token(sender.id, game_id)

    response = client.post(
        "/card/event/send-card",
        json={"card_id": card.id, "target_player_id": receiver.id},
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200

    # Verificar que el WS fue llamado correctamente
    mock_notify.assert_awaited_once()
    args, kwargs = mock_notify.call_args
    assert kwargs["sender_id"] == sender.id
    assert kwargs["receiver_id"] == receiver.id
    assert kwargs["card_id"] == card.id
    assert kwargs["card_name"] == "Watson"
