"""Player Models."""

from sqlalchemy import (
    Integer,
    String,
    Boolean,
    ForeignKey,
    Date,
    CheckConstraint,
)
from sqlalchemy.orm import relationship, mapped_column, Mapped
from datetime import date

from app.models.db import Base
from typing import List, TYPE_CHECKING

# Avoid circular dependencies
if TYPE_CHECKING:
    from app.game.models import Game
    from app.card.models import Card


class Player(Base):
    """
    Represent a player

    """

    __tablename__ = "player"

    id: Mapped[int] = mapped_column(Integer,
                                    primary_key=True,
                                    autoincrement=True)
    name: Mapped[str] = mapped_column(String)
    avatar_id: Mapped[int] = mapped_column(Integer)
    birthday: Mapped[date] = mapped_column(Date)
    rol: Mapped[str] = mapped_column(String, nullable=True)
    is_host: Mapped[bool] = mapped_column(Boolean)
    is_disgrace_social: Mapped[bool] = mapped_column(Boolean, default=False)

    game_id: Mapped[int] = mapped_column(ForeignKey("game.id"))
    game: Mapped["Game"] = relationship("Game", back_populates="player")

    cards: Mapped[List["Card"]] = relationship(
        back_populates="player", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint("LENGTH(name) <= 20", name="tags_name"),
        CheckConstraint("avatar_id >=0 AND avatar_id <=9",
                        name="tags_avatars"),
    )
