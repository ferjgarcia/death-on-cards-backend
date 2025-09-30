# tests/test_tablePlayer.py

import pytest
from sqlalchemy.exc import IntegrityError, DataError
from app.player.models import Player
from datetime import date
from conftest import db_session as session

def test_table_player(session):
    # Create a Player
    new_player = Player(
        name="Juanpa",
        avatar_id=1,
        birthday=date.today(),
        rol="MURDERER",
        is_host=False,
        game_id=13
    )
    
    session.add(new_player)
    session.commit()

    player = session.query(Player).filter_by(name="Juanpa").one()
    
    assert player.id is not None
    assert player.name =="Juanpa"
    assert player.avatar_id == 1
    assert player.birthday.day == date.today().day
    assert player.birthday.month == date.today().month
    assert player.rol == "MURDERER"
    assert player.is_host == False
    assert player.game_id == 13
    

def test_player_long_name(session):
    long_name = "X" * 22
    new_player = Player(
        name=long_name,
        avatar_id=1,
        birthday=date.today(),
        rol="MURDERER",
        is_host=False,
        game_id=14
    )
    
    session.add(new_player)
    with pytest.raises((DataError, IntegrityError)):
        session.commit()
    session.rollback()

def test_player_wrong_avatar(session):
    # Create a Player
    new_player = Player(
        name="Pampita",
        avatar_id=11111,
        birthday=date.today(),
        rol="MURDERER",
        is_host=False,
        game_id=15
    )
    
    session.add(new_player)
    with pytest.raises((DataError, IntegrityError)):
        session.commit()
    session.rollback()

def test_player_text_avatar(session):
    # Create a Player
    new_player = Player(
        name="Pampita",
        avatar_id="pepe",
        birthday=date.today(),
        rol="MURDERER",
        is_host=False,
        game_id=15
    )
    
    session.add(new_player)
    with pytest.raises((DataError, IntegrityError)):
        session.commit()
    session.rollback()