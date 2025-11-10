import pytest
from datetime import date, timedelta
from jose import jwt
from fastapi import status
from settings import SECRET_KEY, ALGORITHM

# ------------------------------------------------------
# FIXTURE: Setup básico para los tests del Card Trade
# ------------------------------------------------------
@pytest.fixture
def setup_game_with_card_trade(db_session):
    from app.game.models import Game
    from app.player.models import Player
    from app.card.models import Card

    # Crear juego
    game = Game(
        name="Test Card Trade",
        status="IN_PROGRESS",
        max_players=4,
    )

    # Jugador 1 (el que juega la carta)
    player1 = Player(
        name="Player One",
        avatar_id=1,
        birthday=date.today(),
        rol="DETECTIVE",
        is_host=True,
    )

    # Jugador 2 (objetivo)
    player2 = Player(
        name="Player Two",
        avatar_id=2,
        birthday=date.today(),
        rol="MURDERER",
        is_host=False,
    )

    # Agregar al juego
    game.player.extend([player1, player2])
    db_session.add(game)
    db_session.commit()
    db_session.refresh(game)

    # Setear el turno actual
    game.current_turn = player1.id
    db_session.commit()

    # Carta de evento válida
    card_event = Card(
        name="Card trade",
        type="EVENT",
        ubication="HAND",
        player_id=player1.id,
        game_id=game.id,
        is_visible=False,
    )
    db_session.add(card_event)
    db_session.commit()
    db_session.refresh(card_event)

    return {
        "game_id": game.id,
        "player1_id": player1.id,
        "player2_id": player2.id,
        "card_event_id": card_event.id,
    }


# ------------------------------------------------------
# FUNCIONES AUXILIARES
# ------------------------------------------------------
def create_token(player_id: int, game_id: int):
    payload = {"sub": str(player_id), "game_id": game_id}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)



# ------------------------------------------------------
# TESTS
# ------------------------------------------------------

def test_card_trade_success(client, setup_game_with_card_trade):
    """
    Caso feliz: el jugador juega 'Card Trade' correctamente.
    """
    data = setup_game_with_card_trade
    token = create_token(data["player1_id"], data["game_id"])

    response = client.post(
        "/card/event/card-trade",
        json={
            "event_card_id": data["card_event_id"],
            "player_id": data["player2_id"],
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == status.HTTP_204_NO_CONTENT


def test_card_trade_invalid_card(client, setup_game_with_card_trade, db_session):
    """
    Falla: el jugador intenta jugar una carta que no es 'Card trade'.
    """
    from app.card.models import Card

    data = setup_game_with_card_trade
    token = create_token(data["player1_id"], data["game_id"])

    # Crear carta inválida
    bad_card = Card(
        name="Whisky",
        type="OBJECT",
        ubication="HAND",
        is_visible = False,
        player_id=data["player1_id"],
        game_id=data["game_id"],
    )
    db_session.add(bad_card)
    db_session.commit()

    response = client.post(
        "/card/event/card-trade",
        json={
            "event_card_id": bad_card.id,
            "player_id": data["player2_id"],
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 400
    assert "Invalid event card" in response.text


def test_card_trade_not_your_turn(client, setup_game_with_card_trade, db_session):
    """
    Falla: otro jugador intenta usar la carta cuando no es su turno.
    """
    data = setup_game_with_card_trade
    token = create_token(data["player2_id"], data["game_id"])

    response = client.post(
        "/card/event/card-trade",
        json={
            "event_card_id": data["card_event_id"],
            "player_id": data["player1_id"],
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403
    assert "Not your turn" in response.text


def test_card_trade_target_not_found(client, setup_game_with_card_trade):
    """
    Falla: el objetivo no existe.
    """
    data = setup_game_with_card_trade
    token = create_token(data["player1_id"], data["game_id"])

    response = client.post(
        "/card/event/card-trade",
        json={
            "event_card_id": data["card_event_id"],
            "player_id": 999,  # ID inexistente
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 404
    assert "Target player not found" in response.text


def test_card_trade_invalid_token(client, setup_game_with_card_trade):
    """
    Falla: el token es inválido o expirado.
    """
    data = setup_game_with_card_trade

    response = client.post(
        "/card/event/card-trade",
        json={
            "event_card_id": data["card_event_id"],
            "player_id": data["player2_id"],
        },
        headers={"Authorization": "Bearer invalid.token"},
    )

    assert response.status_code == 401
    assert "Invalid token" in response.text
