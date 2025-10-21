# backend/cardgame/src/app/game
    
"""Game Models."""

from sqlalchemy import Integer, String, Boolean, CheckConstraint
from sqlalchemy.orm import mapped_column, relationship, Mapped
from app.models.db import Base
from typing import List, TYPE_CHECKING

if TYPE_CHECKING:
    from app.player.models import Player
    from app.card.models import Card


class Game(Base):
    """
    Represent a game

    """

    __tablename__ = "game"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] =  mapped_column(String, unique=True)
    is_public: Mapped[bool] = mapped_column(Boolean, default= True)
    status: Mapped[str] = mapped_column(String)
    max_players: Mapped[int] = mapped_column(Integer)
    current_turn: Mapped[int] = mapped_column(Integer, nullable=True)

    player: Mapped[List["Player"]] = relationship("Player", back_populates="game", cascade="all, delete-orphan") 
    cards: Mapped[List["Card"]] = relationship("Card", back_populates="game", cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint("max_players >= 2 AND max_players <= 6", name="max_players_range"),
        CheckConstraint("name IS NOT NULL AND LENGTH(name) <= 20", name="tags_name"),
    )

