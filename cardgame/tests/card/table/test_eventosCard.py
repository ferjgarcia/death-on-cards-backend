import pytest
from app.models.db import Base
from app.card.models import Card
from app.card.services import CardService
from unittest.mock import patch
from fastapi import HTTPException


# --- TESTS DE EVENTOS DE CARTA ---

def setup_event_test(db_session, full_game_in_db):
    """Función de utilidad para configurar el juego, jugadores, turno y cartas para eventos."""
    game = full_game_in_db
    player = game.player[0]

    # 1. Establecer el turno
    game.current_turn = player.id
    db_session.commit()

    # 2. Asegurarse de que el jugador tenga la carta de evento correcta en la mano
    # Primero, eliminamos todas las cartas de la mano del jugador para control total
    db_session.query(Card).filter(Card.player_id == player.id).delete()
    
    # Crear la carta de evento 'Look into the Ashes' en la mano del jugador
    event_card = Card(
        name="Look into the ashes", 
        type="EVENT", 
        game=game, 
        player=player, 
        ubication="HAND", 
        is_visible=False
    )
    db_session.add(event_card)

    # 3. Llenar la pila de descarte con al menos 5 cartas (necesarias para el éxito)
    discard_cards_names = [f"Discard {i}" for i in range(10)] # 10 cartas en total
    
    for i, name in enumerate(discard_cards_names):
        discard_card = Card(
            name=name, 
            type="NORMAL", 
            game=game, 
            ubication="DISCARD", 
            # La última (la cima) es visible, el resto invisible
            is_visible=(i == 9) 
        )
        db_session.add(discard_card)

    db_session.commit()
    db_session.refresh(event_card)
    
    return game, player, event_card

def test_look_into_the_ashes_success(db_session, full_game_in_db):
    """
    Verifica el flujo de éxito: muestra las 5 cartas superiores del descarte 
    y consume la carta de evento.
    """
    # --- SETUP ---
    game, player, event_card = setup_event_test(db_session, full_game_in_db)
    service = CardService(db=db_session)
    
    # Mockear 'get_last_five_discard' para que devuelva un resultado controlable
    # La función original debe ser mockeada para evitar la dependencia de su implementación,
    # aunque en este caso, se asume que devolvería la lista de cartas DTO.
    mock_result = [{"name": f"Card {i}", "id": i} for i in range(5)]
    
    with patch.object(service, 'get_last_five_discard', return_value=mock_result) as mock_get_discards:
        
        # --- ACTION ---
        result = service.look_into_the_ashes_event(
            game_id=game.id, 
            player_id=player.id, 
            card_event_id=event_card.id
        )

        # --- ASSERTIONS ---
        
        # 1. Resultado de la función: Debe devolver las 5 cartas del descarte
        assert len(result) == 5, "Debe devolver exactamente 5 cartas del descarte."
        assert result == mock_result, "El resultado no coincide con las cartas esperadas."

        # 3. Verificación de llamadas: Se debe haber llamado a la función de servicio
        mock_get_discards.assert_called_once_with(game.id)


def test_look_into_the_ashes_failure_not_your_turn(db_session, full_game_in_db):
    """Verifica que falla si no es el turno del jugador."""
    game, player, event_card = setup_event_test(db_session, full_game_in_db)
    service = CardService(db=db_session)
    
    # Asignar el turno a otro jugador
    game.current_turn = game.player[1].id
    db_session.commit()
    
    with pytest.raises(HTTPException) as exc_info:
        service.look_into_the_ashes_event(
            game_id=game.id, 
            player_id=player.id, 
            card_event_id=event_card.id
        )

    assert exc_info.value.status_code == 403
    assert "Not your turn" in exc_info.value.detail


def test_look_into_the_ashes_failure_wrong_card_name(db_session, full_game_in_db):
    """Verifica que falla si la carta jugada no es 'Look into the Ashes'."""
    game, player, event_card = setup_event_test(db_session, full_game_in_db)
    service = CardService(db=db_session)
    
    # Cambiar el nombre de la carta para simular el error
    event_card.name = "Wrong Event Card"
    db_session.commit()
    
    with pytest.raises(HTTPException) as exc_info:
        service.look_into_the_ashes_event(
            game_id=game.id, 
            player_id=player.id, 
            card_event_id=event_card.id
        )

    assert exc_info.value.status_code == 400
    assert "The provided card ID is not 'Look into the ashes'" in exc_info.value.detail


def test_look_into_the_ashes_failure_wrong_card_ubication(db_session, full_game_in_db):
    """Verifica que falla si la carta no está en la mano."""
    game, player, event_card = setup_event_test(db_session, full_game_in_db)
    service = CardService(db=db_session)
    
    # Mover la carta de la mano a "SET"
    event_card.ubication = "SET"
    db_session.commit()
    
    with pytest.raises(HTTPException) as exc_info:
        service.look_into_the_ashes_event(
            game_id=game.id, 
            player_id=player.id, 
            card_event_id=event_card.id
        )

    assert exc_info.value.status_code == 400
    assert "You can only play event cards from your hand." in exc_info.value.detail


def test_look_into_the_ashes_failure_not_found(db_session, full_game_in_db):
    """Verifica fallos por elementos no encontrados (juego, jugador, carta)."""
    game, player, event_card = setup_event_test(db_session, full_game_in_db)
    service = CardService(db=db_session)

    # Escenario 1: Carta de evento no encontrada
    with pytest.raises(HTTPException) as exc_info:
        service.look_into_the_ashes_event(
            game_id=game.id, 
            player_id=player.id, 
            card_event_id=99999 # ID inexistente
        )
    assert exc_info.value.status_code == 404
    assert "Event card not found" in exc_info.value.detail
    
    # Escenario 2: Jugador no encontrado (aunque el ID del jugador exista)
    with pytest.raises(HTTPException) as exc_info:
        service.look_into_the_ashes_event(
            game_id=game.id, 
            player_id=99999, # ID de jugador inexistente
            card_event_id=event_card.id
        )
    assert exc_info.value.status_code == 403
    assert "Player not in this game" in exc_info.value.detail
    
    # Escenario 3: Juego no encontrado
    with pytest.raises(HTTPException) as exc_info:
        service.look_into_the_ashes_event(
            game_id=99999, # ID de juego inexistente
            player_id=player.id,
            card_event_id=event_card.id
        )
    assert exc_info.value.status_code == 404
    assert "Game not found" in exc_info.value.detail