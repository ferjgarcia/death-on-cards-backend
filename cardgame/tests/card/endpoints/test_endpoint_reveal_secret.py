from http import client
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from jose import jwt
#from cardgame.tests.conftest import db_session
from settings import SECRET_KEY, ALGORITHM
from unittest.mock import AsyncMock


def create_token(player_id: int, game_id: int) -> str:
    return jwt.encode({"sub": str(player_id), "game_id": game_id}, SECRET_KEY, algorithm=ALGORITHM)


def _give_cards_in_hand(db: Session, player_id: int, game_id: int, name: str, count: int) -> list[int]:
    """Helper: create 'count' cards in HAND for player and return their ids."""
    from app.card.models import Card

    ids: list[int] = []
    for _ in range(count):
        c = Card(
            game_id=game_id,
            player_id=player_id,
            name=name,
            type="DETECTIVE",
            ubication="HAND",
            is_visible=False,
        )
        db.add(c)
        db.flush()
        ids.append(c.id)
    db.commit()
    return ids


def _get_secret_cards_ordered(db: Session, player_id: int):
    from app.card.models import Card

    return (
        db.query(Card)
        .filter(Card.player_id == player_id, Card.ubication == "SECRET")
        .order_by(Card.hand_secret_order)
        .all()
    )


def test_reveal_secret_poirot_attacker_picks_index(client: TestClient, full_game_in_db, db_session: Session, monkeypatch):
    """
    Caso 1: El atacante juega un set de "Hercule Poirot" (x3) y elige cuál secreto del
    jugador víctima revelar (por índice).
    """
    from app.player.models import Player

    game = full_game_in_db
    game_id = game.id

    # Host (jugador 0) inicia la partida (reparte roles y secretos)
    host: Player = next(p for p in game.player if p.is_host)
    host_token = create_token(host.id, game_id)
    resp = client.post("/games/start", headers={"Authorization": f"Bearer {host_token}"})
    assert resp.status_code == 200, resp.text

    # Seleccionamos atacante y víctima
    attacker: Player = host
    victim: Player = next(p for p in game.player if p.id != attacker.id)

    # El turno es del atacante y le damos el set válido (Hercule Poirot x3)
    game.current_turn = attacker.id
    db_session.commit()

    attacker_token = create_token(attacker.id, game_id)
    poirot_ids = _give_cards_in_hand(db_session, attacker.id, game_id, "Hercule Poirot", 3)

    # Jugar el set
    set_resp = client.post(
        "/card/set",
        json={"cards_id": poirot_ids},
        headers={"Authorization": f"Bearer {attacker_token}"},
    )
    assert set_resp.status_code in (200, 204), set_resp.text

    # Secretos del victimario antes de revelar
    victim_secrets_before = _get_secret_cards_ordered(db_session, victim.id)
    assert len(victim_secrets_before) >= 1, "El jugador víctima debe tener secretos"

    # Vamos a revelar el secreto en índice 1 (si existe, si no, 0)
    target_index = 1 if len(victim_secrets_before) > 1 else 0
    card_expected = victim_secrets_before[target_index]

    # Mock de notificación WS
    mock_notify = AsyncMock()
    monkeypatch.setattr(
        "app.websocket.manager.websocket_manager.notify_reveal_secret",
        mock_notify,
    )

    # Llamar endpoint de revelar secreto (atacante elige)
    reveal_resp = client.post(
        "/card/event/reveal-secret",
        json={
            "target_player_id": victim.id,
            "card_index": target_index,
        },
        headers={"Authorization": f"Bearer {attacker_token}"},
    )
    assert reveal_resp.status_code == 200, reveal_resp.text

    # Verificar que el secreto elegido fue revelado y reindexado el resto
    db_session.refresh(card_expected)
    assert card_expected.is_visible is True

    remaining = _get_secret_cards_ordered(db_session, victim.id)
    # Deben estar reindexados 0..n-1 sin None entre medio
    assert all(c.hand_secret_order == i for i, c in enumerate(remaining))

    # El WS fue notificado
    mock_notify.assert_called_once()


def test_reveal_secret_satterthwaite_victim_picks_index(client: TestClient, full_game_in_db, db_session: Session, monkeypatch):
    """
    Caso 2: El atacante juega un set de "Mr Satterthwaite" (x2) y la víctima elige
    cuál de sus secretos revelar (ella misma invoca el endpoint).
    """
    from app.player.models import Player

    game = full_game_in_db
    game_id = game.id

    # Iniciar partida
    host: Player = next(p for p in game.player if p.is_host)
    host_token = create_token(host.id, game_id)
    resp = client.post("/games/start", headers={"Authorization": f"Bearer {host_token}"})
    assert resp.status_code == 200

    # Definir atacante y víctima
    attacker: Player = host
    victim: Player = next(p for p in game.player if p.id != attacker.id)

    # Turno del atacante + set Satterthwaite x2
    game.current_turn = attacker.id
    db_session.commit()

    attacker_token = create_token(attacker.id, game_id)
    sat_ids = _give_cards_in_hand(db_session, attacker.id, game_id, "Mr Satterthwaite", 2)

    set_resp = client.post(
        "/card/set",
        json={"cards_id": sat_ids},
        headers={"Authorization": f"Bearer {attacker_token}"},
    )
    assert set_resp.status_code in (200, 204)

    # La víctima elige qué secreto revelar: tomamos el último índice disponible
    victim_secrets_before = _get_secret_cards_ordered(db_session, victim.id)
    assert len(victim_secrets_before) >= 1
    target_index = len(victim_secrets_before) - 1
    expected = victim_secrets_before[target_index]

    # Mock WS
    mock_notify = AsyncMock()
    monkeypatch.setattr(
        "app.websocket.manager.websocket_manager.notify_reveal_secret",
        mock_notify,
    )

    # La víctima invoca el endpoint contra sí misma
    victim_token = create_token(victim.id, game_id)
    reveal_resp = client.post(
        "/card/event/reveal-secret",
        json={
            "target_player_id": victim.id,
            "card_index": target_index,
        },
        headers={"Authorization": f"Bearer {victim_token}"},
    )
    assert reveal_resp.status_code == 200, reveal_resp.text

    db_session.refresh(expected)
    assert expected.is_visible is True

    remaining = _get_secret_cards_ordered(db_session, victim.id)
    assert all(c.hand_secret_order == i for i, c in enumerate(remaining))
    mock_notify.assert_called_once()

def test_reveal_all_secret_cards_until_empty(client: TestClient, full_game_in_db, db_session: Session, monkeypatch):
    """
    Caso 3: Se revelan todas las cartas secretas de un jugador, una por una,
    verificando que siempre se revele la carta correcta (por índice) y que
    al final el jugador quede sin secretos.
    """
    from app.player.models import Player

    game = full_game_in_db
    game_id = game.id

    # Iniciar partida
    host: Player = next(p for p in game.player if p.is_host)
    host_token = create_token(host.id, game_id)
    resp = client.post("/games/start", headers={"Authorization": f"Bearer {host_token}"})
    assert resp.status_code == 200

    # Jugadores
    attacker: Player = host
    victim: Player = next(p for p in game.player if p.id != attacker.id)

    # Forzamos turno del atacante
    game.current_turn = attacker.id
    db_session.commit()

    # El atacante juega el set "Mr Satterthwaite x2"
    attacker_token = create_token(attacker.id, game_id)
    sat_ids = _give_cards_in_hand(db_session, attacker.id, game_id, "Mr Satterthwaite", 2)
    set_resp = client.post(
        "/card/set",
        json={"cards_id": sat_ids},
        headers={"Authorization": f"Bearer {attacker_token}"},
    )
    assert set_resp.status_code in (200, 204)

    # Mock del WS
    mock_notify = AsyncMock()
    monkeypatch.setattr(
        "app.websocket.manager.websocket_manager.notify_reveal_secret",
        mock_notify,
    )

    # Token de la víctima
    victim_token = create_token(victim.id, game_id)

    # Obtener los secretos iniciales
    victim_secrets = _get_secret_cards_ordered(db_session, victim.id)
    initial_count = len(victim_secrets)
    assert initial_count > 0

    # Revelar cada carta una por una
    for i in range(initial_count):
        db_session.expire_all()

        secrets_before = _get_secret_cards_ordered(db_session, victim.id)
        assert len(secrets_before) == initial_count, \
            f"Debería seguir habiendo {initial_count} secretos visibles u ocultos"

        chosen_secret = secrets_before[i]
        reveal_resp = client.post(
            "/card/event/reveal-secret",
            json={"target_player_id": victim.id, "card_index": i},
            headers={"Authorization": f"Bearer {attacker_token}"},
        )
        assert reveal_resp.status_code == 200, reveal_resp.text

        db_session.refresh(chosen_secret)
        assert chosen_secret.is_visible is True, "La carta elegida debería estar visible"

    # ✅ Finalmente, el jugador no debe tener secretos
    final_secrets = _get_secret_cards_ordered(db_session, victim.id)
    assert all(c.is_visible for c in final_secrets), "Todas las cartas deberían estar visibles al final"    
    
def test_reveal_all_secret_cards_attacker_picks_index(client: TestClient, full_game_in_db, db_session: Session, monkeypatch):
    """
    Caso 4: El atacante juega un set de "Mr Satterthwaite" (x2) y elige él mismo
    qué secreto del jugador víctima revelar. Se repite el proceso hasta que
    la víctima se queda sin cartas secretas.
    """
    from app.player.models import Player

    game = full_game_in_db
    game_id = game.id

    # Iniciar la partida
    host: Player = next(p for p in game.player if p.is_host)
    host_token = create_token(host.id, game_id)
    resp = client.post("/games/start", headers={"Authorization": f"Bearer {host_token}"})
    assert resp.status_code == 200

    # Jugadores
    attacker: Player = host
    victim: Player = next(p for p in game.player if p.id != attacker.id)

    # Turno del atacante
    game.current_turn = attacker.id
    db_session.commit()

    # El atacante juega un set "Mr Satterthwaite x2"
    attacker_token = create_token(attacker.id, game_id)
    sat_ids = _give_cards_in_hand(db_session, attacker.id, game_id, "Mr Satterthwaite", 2)
    set_resp = client.post(
        "/card/set",
        json={"cards_id": sat_ids},
        headers={"Authorization": f"Bearer {attacker_token}"},
    )
    assert set_resp.status_code in (200, 204)

    # Mock del WS
    mock_notify = AsyncMock()
    monkeypatch.setattr(
        "app.websocket.manager.websocket_manager.notify_reveal_secret",
        mock_notify,
    )

    # Obtener las cartas secretas iniciales del jugador víctima
    victim_secrets = _get_secret_cards_ordered(db_session, victim.id)
    initial_count = len(victim_secrets)
    assert initial_count > 0

    # Revelar una a una elegida por el atacante
    for i in range(initial_count):
        db_session.expire_all()

        secrets_before = _get_secret_cards_ordered(db_session, victim.id)
        assert len(secrets_before) == initial_count, \
            f"Debería seguir habiendo {initial_count} secretos visibles u ocultos"

        chosen_secret = secrets_before[i]
        reveal_resp = client.post(
            "/card/event/reveal-secret",
            json={"target_player_id": victim.id, "card_index": i},
            headers={"Authorization": f"Bearer {attacker_token}"},
        )
        assert reveal_resp.status_code == 200, reveal_resp.text

        db_session.refresh(chosen_secret)
        assert chosen_secret.is_visible is True, "La carta elegida debería estar visible"

    # ✅ Al final, la víctima no debe tener secretos
    final_secrets = _get_secret_cards_ordered(db_session, victim.id)
    assert all(c.is_visible for c in final_secrets), "Todas las cartas deberían estar visibles al final"