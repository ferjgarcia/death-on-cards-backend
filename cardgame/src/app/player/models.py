"""Player Models."""

from sqlalchemy import Integer, String, Boolean, ForeignKey
from sqlalchemy.orm import relationship, mapped_column
from sqlalchemy.orm import Mapped
from datetime import date
from sqlalchemy import Date
from app.models.db import Base
# from app.models import game_cards
from typing import List
from sqlalchemy import CheckConstraint

class Player(Base):
    """
    Represent a player

    """
    __tablename__ = "player"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] =  mapped_column(String)
    avatar_id: Mapped[int] =  mapped_column(Integer)
    birthday: Mapped[date] = mapped_column(Date)
    rol: Mapped[str] = mapped_column(String, nullable=True)
    is_host: Mapped[bool] = mapped_column(Boolean)
    # social_disgrace proxima funcionalidad

    #PARA RELACIÓN JUGADOR-PARTIDA
    game_id: Mapped[int] = mapped_column(ForeignKey("game.id"))
    game: Mapped["Game"] = relationship("Game", back_populates="player")
    
    # Relación para acceder a las cartas del jugador (RELACION JUGADOR CARTA)
    # card: Mapped[List["Card"]] = relationship(back_populates="player")

    __table_args__ = (
        CheckConstraint("LENGTH(name) <= 20", name="tags_name"),
        CheckConstraint("avatar_id >=1 AND avatar_id <=6", name="tags_avatars"),
    )

    
    