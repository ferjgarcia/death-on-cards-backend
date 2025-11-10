import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from jose import jwt, JWTError

from settings import SECRET_KEY, ALGORITHM

from app.websocket.manager import websocket_manager
from app.card.services import CardService
from app.player.services import PlayerService
from app.game.models import Game
from app.player.models import Player
from datetime import date

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.card.endpoints import (
    get_secret_cards_by_player,
    transfer_revealed_secret_endpoint,
    point_suspicion,
    reveal_secret_card_endpoint,
    request_reveal_secret_endpoint,
)
from app.card.models import Card, CardTrade
from app.card.schemas import PointSuspicionRequest
from app.card.dtos import CardType


@pytest.mark.asyncio
async def test_websocket_manager_notify_and_votes(monkeypatch):
    calls = []

    async def fake_broadcast(message, game_id):
        calls.append((message, game_id))

    monkeypatch.setattr(
        "app.websocket.manager.websocket_manager.broadcast_to_game",
        AsyncMock(side_effect=fake_broadcast),
    )

    await websocket_manager.notify_game_start(11, {"state": "x"})
    await websocket_manager.notify_cards_dealt(11)
    await websocket_manager.notify_card_sent(11, 1, "A", 2, "B", 123, "Some card")
    await websocket_manager.notify_dead_card_folly_started(11, 1, "A", "left")
    await websocket_manager.notify_point_suspicious_started(11, 1, "A")
    await websocket_manager.notify_suspicion_result(11, 2, "B", 3)

    assert any(m[0].get("type") == "game_start" for m in calls)
    assert any(m[0].get("event") == "cards_dealt" for m in calls)
    assert any(m[0].get("description") == "dead_card_folly" for m in calls)

    websocket_manager.clear_votes(99)
    assert websocket_manager.get_votes(99) == {}

    websocket_manager.add_vote(99, 10, 20)
    assert websocket_manager.get_votes(99) == {10: 20}

    with pytest.raises(Exception):
        websocket_manager.add_vote(99, 10, 30)


def test_websocket_manager_disconnect_cleanup():
    wm = websocket_manager
    ws_a = object()
    ws_b = object()
    wm.active_connections[7] = {"p1": ws_a, "p2": ws_b}

    wm.disconnect(7, "p1")
    assert "p1" not in wm.active_connections.get(7, {})

    wm.disconnect(7, "p2")
    assert 7 not in wm.active_connections


def test_card_service_small_helpers(full_game_in_db, db_session):
    game_id = full_game_in_db.id
    service = CardService(db_session)

    deck_count = service.get_deck_count(game_id)
    assert isinstance(deck_count, dict)
    assert "deck_count" in deck_count

    top = service.get_top_discard(game_id)
    assert isinstance(top, dict)
    assert "last_discard" in top

    last_five = service.get_last_five_discard(game_id)
    assert isinstance(last_five, dict)
    assert "top_discards" in last_five


def test_create_deck_and_deal_and_deal_secret_roles(db_session):
    game = Game(name="coverage_game_1", is_public=True, status="CREATED", max_players=3, current_turn=None)
    db_session.add(game)
    db_session.flush()

    players = []
    for i in range(3):
        p = Player(name=f"P{i}", avatar_id=0, birthday=date.today(), is_host=(i==0), is_disgrace_social=False, game=game)
        players.append(p)
        db_session.add(p)

    db_session.commit()

    service = CardService(db_session)

    all_cards = service.create_deck_and_deal(game.id)
    assert isinstance(all_cards, list)
    assert len(all_cards) > 0

    secret_cards = service.deal_secret_roles(game)
    assert len(secret_cards) == len(players) * 3
    secret_db = db_session.query(type(secret_cards[0])).filter_by(ubication="SECRET").count()
    assert secret_db >= len(secret_cards)


def test_request_reveal_secret_endpoint(client, full_game_in_db, db_session, monkeypatch):
    host = next(p for p in full_game_in_db.player if p.is_host)
    others = [p for p in full_game_in_db.player if not p.is_host]
    assert others, "Need at least one non-host player in fixture"
    target = others[0]

    token = jwt.encode({"sub": str(host.id), "game_id": full_game_in_db.id}, SECRET_KEY, algorithm=ALGORITHM)

    mock_player_req = MagicMock()
    mock_player_req.name = host.name

    mock_player_target = MagicMock()
    mock_player_target.name = target.name

    monkeypatch.setattr("app.player.services.PlayerService.get_info_player", lambda self, pid: mock_player_req if pid == host.id else mock_player_target)
    monkeypatch.setattr("app.websocket.manager.websocket_manager.notify_request_reveal_own_secret", AsyncMock())

    response = client.post(
        "/card/event/request-reveal-secret",
        json={"target_player_id": target.id},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["target_player_id"] == target.id
    assert "target_player_name" in body


@pytest.fixture
def mock_db_session():
    return MagicMock(spec=Session)

@pytest.fixture
def mock_card_service():
    return MagicMock(spec=CardService)

@pytest.fixture
def mock_player_service():
    service = MagicMock(spec=PlayerService)
    service.get_attribute_player.return_value = False
    return service

@pytest.fixture
def mock_game():
    game = MagicMock(spec=Game)
    game.id = 1
    game.current_turn = 1
    game.status = "ACTIVE"
    return game

@pytest.fixture
def mock_player():
    player = MagicMock(spec=Player)
    player.id = 1
    player.game_id = 1
    return player

@pytest.fixture
def mock_card():
    card = MagicMock(spec=Card)
    card.id = 100
    card.name = "Test Card"
    card.player_id = 1
    card.game_id = 1
    card.ubication = "HAND"
    return card


def test_transfer_card_to_hand_full(mock_db_session, mock_player):
    service = CardService(mock_db_session)
    mock_card_instance = MagicMock(spec=Card)
    
    mock_db_session.query.return_value.filter.return_value.count.return_value = 6
    
    with pytest.raises(HTTPException) as exc_info:
        service._transfer_card_to_hand(mock_player, mock_card_instance)
        
    assert exc_info.value.status_code == 400
    assert "Hand is full" in exc_info.value.detail

def test_add_card_from_discard_not_in_top_5(mock_db_session, mock_game, mock_player):
    mock_db_session.query.return_value.filter.return_value.first.side_effect = [
        mock_game,
        mock_player,
        MagicMock(),
    ]
    
    with patch('app.card.services.PlayerService', MagicMock()) as MockPlayerService:
        MockPlayerService.return_value.get_attribute_player.return_value = False
        service = CardService(mock_db_session)

        mock_db_session.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = [
            MagicMock(id=1), MagicMock(id=2), MagicMock(id=3), MagicMock(id=4), MagicMock(id=5)
        ]

        with pytest.raises(HTTPException) as exc_info:
            service.add_card_from_discard_to_hand(
                game_id=1, 
                player_id=1, 
                card_event_id=10, 
                selected_card_id=99
            )
            
        assert exc_info.value.status_code == 400
        assert "not in the top 5" in exc_info.value.detail

@pytest.mark.asyncio
async def test_play_early_train_invalid_card(mock_db_session, mock_game, mock_player, mock_card):
    mock_card.name = "Not Early Train"
    
    mock_db_session.query.return_value.filter.return_value.first.side_effect = [
        mock_game,
        mock_player,
        mock_card
    ]
    
    with patch('app.card.services.PlayerService', MagicMock()) as MockPlayerService:
        MockPlayerService.return_value.get_attribute_player.return_value = False
        service = CardService(mock_db_session)

        with pytest.raises(HTTPException) as exc_info:
            await service.play_early_train_to_paddington(
                game_id=1, 
                player_id=1, 
                card_event_id=100
            )
            
        assert exc_info.value.status_code == 400
        assert "Invalid event card" in exc_info.value.detail

@pytest.mark.asyncio
async def test_add_to_set_wildcard(mock_db_session, mock_game, mock_player, mock_card):
    mock_card.name = "Harley Quin Wildcard"
    
    mock_db_session.query.return_value.filter.return_value.first.side_effect = [
        mock_game,
        mock_player,
        mock_card
    ]
    
    with patch('app.card.services.PlayerService', MagicMock()) as MockPlayerService:
        MockPlayerService.return_value.get_attribute_player.return_value = False
        service = CardService(mock_db_session)
        
        with pytest.raises(HTTPException) as exc_info:
            await service.add_to_set(
                game_id=1, 
                player_id=1, 
                card_id=100,
                set_id=1
            )
            
        assert exc_info.value.status_code == 400
        assert "Cannot add a Harley Quin Wildcard" in exc_info.value.detail

@pytest.mark.asyncio
async def test_play_dead_card_folly_invalid_way(mock_db_session, mock_game, mock_player, mock_card):
    mock_card.name = "Dead card folly"
    
    mock_db_session.query.return_value.filter.return_value.first.side_effect = [
        mock_game,
        mock_player,
        mock_card
    ]
    
    with patch('app.card.services.PlayerService', MagicMock()) as MockPlayerService:
        MockPlayerService.return_value.get_attribute_player.return_value = False
        service = CardService(mock_db_session)

        with pytest.raises(HTTPException) as exc_info:
            await service.play_dead_card_folly(
                game_id=1, 
                player_id=1, 
                card_event_id=100,
                way="invalid_direction"
            )
            
        assert exc_info.value.status_code == 400
        assert "Invalid 'way' parameter" in exc_info.value.detail

def test_calculate_vote_results_empty(mock_db_session):
    service = CardService(mock_db_session)
    votes = {}
    result = service._calculate_vote_results(votes)
    assert result == {"target_id": None, "votes_count": 0}

@pytest.mark.asyncio
async def test_receive_suspicion_vote_no_target(mock_db_session, mock_game):
    mock_player_1 = MagicMock(spec=Player, id=1, game_id=1)
    mock_player_2 = MagicMock(spec=Player, id=2, game_id=1)
    
    mock_db_session.query.return_value.filter.return_value.first.side_effect = [
        mock_player_1,
        mock_player_2
    ]
    mock_db_session.query.return_value.filter.return_value.count.return_value = 1

    service = CardService(mock_db_session)
    
    with patch('app.card.services.websocket_manager', MagicMock()) as mock_ws_manager, \
         patch.object(CardService, '_calculate_vote_results', return_value={"target_id": None}) as mock_calc:
        
        mock_ws_manager.get_votes.return_value = {1: 2}

        result = await service.receive_suspicion_vote(1, 1, 2)
        
        assert result == {"detail": "Vote complete. No target."}
        mock_ws_manager.clear_votes.assert_called_with(1)
        mock_calc.assert_called_with({1: 2})


mock_payload = {"sub": "1", "game_id": 1}

@pytest.mark.asyncio
async def test_get_secret_cards_no_game_id(mock_db_session):
    with patch('app.card.endpoints.jwt.decode', return_value={"sub": "1"}) as mock_decode:
        with pytest.raises(HTTPException) as exc_info:
            get_secret_cards_by_player(token="fake_token", db=mock_db_session)

        assert exc_info.value.status_code == 500
        assert "Internal server error" in str(exc_info.value.detail)

@pytest.mark.asyncio
async def test_get_secret_cards_jwt_error(mock_db_session):
    with patch('app.card.endpoints.jwt.decode', side_effect=JWTError("Invalid token")) as mock_decode:
        with pytest.raises(HTTPException) as exc_info:
            get_secret_cards_by_player(token="fake_token", db=mock_db_session)
            
        assert exc_info.value.status_code == status.HTTP_401_UNAUTHORIZED
        assert "Invalid authentication credentials" in exc_info.value.detail

@pytest.mark.asyncio
async def test_transfer_secret_generic_exception(mock_db_session, mock_card_service):
    request = MagicMock(
        card_event_id=1, 
        source_player_id=2, 
        revealed_card_index=0, 
        target_player_id=3
    )
    
    with patch('app.card.endpoints.jwt.decode', return_value=mock_payload) as mock_decode, \
         patch('app.card.endpoints.CardService', return_value=mock_card_service) as MockService:
        
        mock_card_service.transfer_revealed_secret.side_effect = Exception("Algo salió mal")
        
        with pytest.raises(HTTPException) as exc_info:
            await transfer_revealed_secret_endpoint(
                transfer_request=request,
                db=mock_db_session,
                token="fake_token"
            )
            
        assert exc_info.value.status_code == 500
        assert "Internal error: Algo salió mal" in exc_info.value.detail

@pytest.mark.asyncio
async def test_point_suspicion_phase1_missing_card_id(mock_db_session, mock_card_service):
    request = PointSuspicionRequest(phase=1, card_event_id=None, player_selected_id=None)
    
    with patch('app.card.endpoints.jwt.decode', return_value=mock_payload):
        with pytest.raises(HTTPException) as exc_info:
            await point_suspicion(request=request, db=mock_db_session, token="fake_token")
            
        assert exc_info.value.status_code == 400
        assert "Missing card_event_id" in exc_info.value.detail

@pytest.mark.asyncio
async def test_point_suspicion_phase2_missing_player_id(mock_db_session, mock_card_service):
    request = PointSuspicionRequest(phase=2, card_event_id=None, player_selected_id=None)
    
    with patch('app.card.endpoints.jwt.decode', return_value=mock_payload):
        with pytest.raises(HTTPException) as exc_info:
            await point_suspicion(request=request, db=mock_db_session, token="fake_token")
            
        assert exc_info.value.status_code == 400
        assert "Missing player_selected_id" in exc_info.value.detail

@pytest.mark.asyncio
async def test_point_suspicion_invalid_phase(mock_db_session, mock_card_service):
    request = PointSuspicionRequest(phase=99, card_event_id=None, player_selected_id=None)
    
    with patch('app.card.endpoints.jwt.decode', return_value=mock_payload):
        with pytest.raises(HTTPException) as exc_info:
            await point_suspicion(request=request, db=mock_db_session, token="fake_token")
            
        assert exc_info.value.status_code == 400
        assert "Invalid phase number" in exc_info.value.detail

@pytest.mark.asyncio
async def test_reveal_secret_card_http_exception(mock_db_session, mock_card_service):
    request = MagicMock(target_player_id=2, card_index=0)
    
    with patch('app.card.endpoints.jwt.decode', return_value=mock_payload), \
         patch('app.card.endpoints.CardService', return_value=mock_card_service):
        
        mock_card_service.reveal_secret_card.side_effect = HTTPException(status_code=404, detail="Not found")
        
        with pytest.raises(HTTPException) as exc_info:
            await reveal_secret_card_endpoint(request, db=mock_db_session, token="fake_token")
            
        assert exc_info.value.status_code == 404
        assert "Not found" in exc_info.value.detail

@pytest.mark.asyncio
async def test_request_reveal_secret_missing_target_id(mock_db_session):
    request_data = {}
    
    with patch('app.card.endpoints.jwt.decode', return_value=mock_payload):
        with pytest.raises(HTTPException) as exc_info:
            await request_reveal_secret_endpoint(request_data, db=mock_db_session, token="fake_token")
            
        assert exc_info.value.status_code == 400
        assert "target_player_id is required" in exc_info.value.detail

def test_look_into_the_ashes_social_disgrace(mock_db_session, mock_game, mock_player):
    mock_db_session.query.return_value.filter.return_value.first.side_effect = [
        mock_game,
        mock_player
    ]
    
    with patch('app.card.services.PlayerService', MagicMock()) as MockPlayerService:
        MockPlayerService.return_value.get_attribute_player.return_value = True
        
        service = CardService(mock_db_session)
        
        with pytest.raises(HTTPException) as exc_info:
            service.look_into_the_ashes_event(game_id=1, player_id=1, card_event_id=100)
            
        assert exc_info.value.status_code == 403
        assert "Player is in social disgrace" in exc_info.value.detail

def test_initiate_card_trade_errors(mock_db_session, mock_game, mock_player):
    service = CardService(mock_db_session)
    mock_player_2 = MagicMock(spec=Player, id=2, game_id=1)
    mock_event_card = MagicMock(spec=Card, id=100, name="Card trade")

    mock_db_session.query.return_value.filter.return_value.first.side_effect = [
        mock_game,
        mock_player,
        mock_player
    ]
    with pytest.raises(HTTPException) as exc_info:
        service.initiate_card_trade(game_id=1, sender_id=1, recipient_id=1, event_card_id=100)
    assert exc_info.value.status_code == 400
    assert "Cannot target yourself" in exc_info.value.detail

    mock_db_session.query.return_value.filter.return_value.first.reset_mock()
    mock_event_card.name = "Wrong Card"
    mock_db_session.query.return_value.filter.return_value.first.side_effect = [
        mock_game,
        mock_player,
        mock_player_2,
        mock_event_card
    ]
    with pytest.raises(HTTPException) as exc_info:
        service.initiate_card_trade(game_id=1, sender_id=1, recipient_id=2, event_card_id=100)
    assert exc_info.value.status_code == 400
    assert "Invalid event card" in exc_info.value.detail

def test_sender_choose_card_errors(mock_db_session):
    service = CardService(mock_db_session)
    mock_trade = MagicMock(spec=CardTrade)
    mock_trade.sender_id = 1
    
    mock_trade.status = "COMPLETED"
    mock_db_session.query.return_value.filter.return_value.first.return_value = mock_trade
    
    with pytest.raises(HTTPException) as exc_info:
        service.sender_choose_card(game_id=1, sender_id=1, event_card_id=99, selected_card_id=200)
    assert exc_info.value.status_code == 400
    assert "Trade not in correct state" in exc_info.value.detail

    mock_trade.status = "AWAITING_SENDER_CHOICE"
    mock_trade.recipient_id = 2
    # trade is returned by first()
    mock_db_session.query.return_value.filter.return_value.first.return_value = mock_trade
    # the subsequent call uses .with_for_update().first() -> ensure it returns None
    mock_db_session.query.return_value.filter.return_value.with_for_update.return_value.first.return_value = None
    with pytest.raises(HTTPException) as exc_info:
        service.sender_choose_card(game_id=1, sender_id=1, event_card_id=99, selected_card_id=200)
    assert exc_info.value.status_code == 404
    assert "Selected card not found in recipient's hand" in exc_info.value.detail

def test_recipient_complete_trade_errors(mock_db_session):
    service = CardService(mock_db_session)
    mock_trade = MagicMock(spec=CardTrade)
    mock_trade.recipient_id = 2
    mock_trade.sender_id = 1
    mock_trade.sender_choice_card_id = 200
    mock_trade.status = "AWAITING_RECIPIENT_CHOICE"
    
    mock_sender_card = MagicMock(spec=Card, id=200, ubication="PENDING_TRADE")
    mock_recipient_card = MagicMock(spec=Card, id=300, ubication="HAND")
    
    # First scenario: sender reserved card not available
    mock_db_session.query.return_value.filter.return_value.first.return_value = mock_trade
    mock_db_session.query.return_value.filter.return_value.with_for_update.return_value.first.return_value = None
    with pytest.raises(HTTPException) as exc_info:
        service.recipient_complete_trade(game_id=1, recipient_id=2, event_card_id=99, recipient_selected_card_id=300)
    assert exc_info.value.status_code == 400
    assert "Reserved sender card not available" in exc_info.value.detail

    # Second scenario: sender card present but recipient selected card not found
    mock_db_session.query.return_value.filter.return_value.with_for_update.return_value.first.side_effect = [mock_sender_card, None]
    with pytest.raises(HTTPException) as exc_info:
        service.recipient_complete_trade(game_id=1, recipient_id=2, event_card_id=99, recipient_selected_card_id=300)
    assert exc_info.value.status_code == 404
    assert "Selected recipient card not found in sender's hand" in exc_info.value.detail

    # Third scenario: both cards present but hand size constraint violated
    # ensure with_for_update returns sender_card then recipient_card
    mock_db_session.query.return_value.filter.return_value.with_for_update.return_value.first.side_effect = [mock_sender_card, mock_recipient_card]
    mock_db_session.query.return_value.filter.return_value.count.return_value = 7
    with pytest.raises(HTTPException) as exc_info:
        service.recipient_complete_trade(game_id=1, recipient_id=2, event_card_id=99, recipient_selected_card_id=300)
    assert exc_info.value.status_code == 400
    assert "Hand size constraint violated" in exc_info.value.detail

@patch('app.card.services.websocket_manager', AsyncMock())
@pytest.mark.asyncio
async def test_add_to_set_errors(mock_db_session, mock_game, mock_player):
    service = CardService(mock_db_session)
    mock_card_to_add = MagicMock(spec=Card, id=100)
    
    mock_db_session.query.return_value.filter.return_value.first.side_effect = [
        mock_game,
        mock_player,
        mock_card_to_add
    ]

    # Ensure PlayerService.get_attribute_player returns False so not in disgrace
    with patch('app.card.services.PlayerService') as MockPlayerService:
        MockPlayerService.return_value.get_attribute_player.return_value = False
        mock_card_to_add.name = "Harley Quin Wildcard"
        with pytest.raises(HTTPException) as exc_info:
            await service.add_to_set(game_id=1, player_id=1, card_id=100, set_id=5)
        assert exc_info.value.status_code == 400
        assert "Cannot add a Harley Quin Wildcard" in exc_info.value.detail

        mock_card_to_add.name = "Poirot"
        mock_db_session.query.return_value.filter.return_value.first.side_effect = [
            mock_game,
            mock_player,
            mock_card_to_add
        ]
        mock_db_session.query.return_value.filter.return_value.all.return_value = [] 
        with pytest.raises(HTTPException) as exc_info:
            await service.add_to_set(game_id=1, player_id=1, card_id=100, set_id=5)
        assert exc_info.value.status_code == 404
        assert "Set not found" in exc_info.value.detail
        
        mock_set_card = MagicMock(spec=Card)
        mock_set_card.name = "Marple"
        mock_db_session.query.return_value.filter.return_value.first.side_effect = [
            mock_game,
            mock_player,
            mock_card_to_add
        ]
        mock_db_session.query.return_value.filter.return_value.all.return_value = [mock_set_card]
        with pytest.raises(HTTPException) as exc_info:
            await service.add_to_set(game_id=1, player_id=1, card_id=100, set_id=5)
        assert exc_info.value.status_code == 400
        assert "Cannot add 'Poirot' to a set of 'Marple'" in exc_info.value.detail

def test_transfer_revealed_secret_errors(mock_db_session, mock_game, mock_player):
    service = CardService(mock_db_session)
    mock_event_card = MagicMock(spec=Card, type="EVENT")
    mock_source_player = MagicMock(spec=Player, id=2)
    mock_target_player = MagicMock(spec=Player, id=3)
    
    mock_db_session.query.return_value.filter.return_value.first.side_effect = [
        mock_game,
        mock_player,
        None
    ]
    with pytest.raises(HTTPException) as exc_info:
        service.transfer_revealed_secret(1, 1, 99, 2, 0, 3)
    assert exc_info.value.status_code == 404
    assert "Event card not found" in exc_info.value.detail

    mock_db_session.query.return_value.filter.return_value.first.side_effect = [
        mock_game,
        mock_player,
        mock_event_card,
        mock_source_player,
        mock_target_player
    ]
    mock_db_session.query.return_value.filter.return_value.order_by.return_value.all.return_value = []
    
    with pytest.raises(HTTPException) as exc_info:
        service.transfer_revealed_secret(1, 1, 99, 2, 0, 3)
    assert exc_info.value.status_code == 400
    assert "Source player has no secret cards" in exc_info.value.detail

    mock_secret_card = MagicMock(spec=Card, is_visible=False)
    mock_db_session.query.return_value.filter.return_value.first.side_effect = [
        mock_game,
        mock_player,
        mock_event_card,
        mock_source_player,
        mock_target_player
    ]
    mock_db_session.query.return_value.filter.return_value.order_by.return_value.all.return_value = [mock_secret_card]

    with pytest.raises(HTTPException) as exc_info:
        service.transfer_revealed_secret(1, 1, 99, 2, 0, 3)
    assert exc_info.value.status_code == 400
    assert "Card must be revealed to transfer it" in exc_info.value.detail