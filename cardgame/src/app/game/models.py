"""Game Models."""

from sqlalchemy import Table, Column, ForeignKey, Integer, String, Boolean
from sqlalchemy.orm import relationship, mapped_column
from sqlalchemy.orm import Mapped
from app.models.db import Base
#from app.models import game_cards
from typing import List
from sqlalchemy import CheckConstraint
from sqlalchemy.orm import Session
from sqlalchemy import event


class Game(Base):
    """
    Represent a game

    """

    __tablename__ = "game"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] =  mapped_column(String)
    is_public: Mapped[bool] = mapped_column(Boolean, default= True)
    status: Mapped[str] = mapped_column(String)
    max_players: Mapped[int] = mapped_column(Integer)

    # Restricción: max_players => 2 y <= 6
    __table_args__ = (
        CheckConstraint("max_players >= 2 AND max_players <= 6", name="max_players_range"),
        CheckConstraint("name IS NOT NULL AND LENGTH(name) <= 20", name="tags_name"),
        #CheckConstraint("num_players >= 0 AND num_players <= max_players", name="num_players_range"),
    )
    # PARA RELACIÓN PARTIDA-JUGADOR
    player: Mapped[List["Player"]] = relationship("Player", back_populates="game", cascade="all, delete-orphan")
    
    #card = relationship("Card", secondary=game_cards, back_populates="game")



