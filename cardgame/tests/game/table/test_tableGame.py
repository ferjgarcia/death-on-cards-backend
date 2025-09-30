# tests/test_tableGame.py

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import IntegrityError, DataError
from app.game.models import Game
from conftest import db_session as session
    
def test_table_game(session):
    """
    Test basic creation of a Game record in the database.
    """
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
    """
    Test that creating a Game with a name exceeding the max length fails.
    """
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
    """
    Test that creating a Game with max_players exceeding allowed limit fails.
    """
    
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
    """
    Test that creating a Game with max_players below allowed limit fails.
    """
    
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
    """
    Test that creating a Game with a null name fails.
    """
    fail_game = Game(
        name= None,
        is_public=True,
        status="CREATED",
        max_players=1
    )
    session.add(fail_game)

    # SQLite rise a DataError, its can be a IntegrityError
    with pytest.raises((DataError, IntegrityError)):
        session.commit()
    session.rollback()
