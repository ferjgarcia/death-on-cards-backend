# backend/cardgame/src/app/game

"""Game Models."""

from sqlalchemy import Integer, String, Boolean
from sqlalchemy.orm import mapped_column
from sqlalchemy.orm import Mapped
from app.models.db import Base
from sqlalchemy import CheckConstraint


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

    __table_args__ = (
        CheckConstraint("max_players >= 2 AND max_players <= 6", name="max_players_range"),
        CheckConstraint("name IS NOT NULL AND LENGTH(name) <= 20", name="tags_name"),
    )

    
