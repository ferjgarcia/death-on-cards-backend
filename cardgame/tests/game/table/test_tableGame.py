# tests/test_tableGame.py

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import IntegrityError, DataError
from app.game.models import Game
from test_models import session


from app.models.db import Base
    
def test_table_game(session):
    # Create game
    new_game = Game(
        name="Test Game",
        is_public=True,
        status="CREATED",
        max_players=4
    )
    
    session.add(new_game)
    session.commit()

    game = session.query(Game).filter_by(name="Test Game").one()
    
    assert game.id is not None
    assert game.name == "Test Game"
    assert game.is_public == True
    assert game.status == "CREATED"
    
    
def test_name_too_long(session):
    long_name = "X" * 25
    fail_game = Game(
        name=long_name,
        is_public=True,
        status="CREATED",
        max_players=4
    )
    session.add(fail_game)

    with pytest.raises((DataError, IntegrityError)):
        session.commit()
    session.rollback()
    
def test_game_excess_max_players(session):
    
    fail_game = Game(
        name="Coca party",
        is_public=True,
        status="CREATED",
        max_players=8
    )
    session.add(fail_game)

    with pytest.raises((DataError, IntegrityError)):
        session.commit()
    session.rollback()
    
        
def test_game_num_players_too_low(session):
    
    fail_game = Game(
        name="1-player",
        is_public=True,
        status="CREATED",
        max_players=1
    )
    session.add(fail_game)

    with pytest.raises((DataError, IntegrityError)):
        session.commit()
    session.rollback()
    
def test_game_null_name(session):
    fail_game = Game(
        name= None,
        is_public=True,
        status="CREATED",
        max_players=1
    )
    session.add(fail_game)

    # En SQLite suele levantar DataError, en otros motores puede ser IntegrityError
    with pytest.raises((DataError, IntegrityError)):
        session.commit()
    session.rollback()
