# backend/cardgame/src/app/game

"""Game Models."""

from sqlalchemy import Integer, String, Boolean, Table, Column, ForeignKey
from sqlalchemy.orm import mapped_column, relationship
from sqlalchemy.orm import Mapped
from app.models.db import Base
from sqlalchemy import CheckConstraint
from typing import List
from sqlalchemy import CheckConstraint
from app.player.models import Player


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
    current_turn: Mapped[int] = mapped_column(Integer, nullable=True)

    __table_args__ = (
        CheckConstraint("max_players >= 2 AND max_players <= 6", name="max_players_range"),
        CheckConstraint("name IS NOT NULL AND LENGTH(name) <= 20", name="tags_name"),
    )
    
    player: Mapped[List["Player"]] = relationship("Player", back_populates="game", cascade="all, delete-orphan") 
    
