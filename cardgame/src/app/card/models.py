"""Card Model"""

from sqlalchemy import Integer, String, Boolean, ForeignKey
from sqlalchemy.orm import relationship, mapped_column, Mapped
from typing import TYPE_CHECKING
from app.models.db import Base

# Avoid circular dependencies: import only for type hinting
if TYPE_CHECKING:
    from app.game.models import Game
    from app.player.models import Player


class Card(Base):
    """
    Represents an instance of a card within a specific game session.
    """

    __tablename__ = "card"

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )
    name: Mapped[str] = mapped_column(String)
    type: Mapped[str] = mapped_column(String)

    # --- GAME-SPECIFIC PROPERTIES ---
    ubication: Mapped[str] = mapped_column(String)
    is_visible: Mapped[bool] = mapped_column(Boolean)

    # --- Card order if in the DECK ---
    deck_order: Mapped[int | None] = mapped_column(
        Integer, nullable=True, default=None
    )
    # --- Card order if in the DISCARD-DECK ---
    discard_order: Mapped[int | None] = mapped_column(
        Integer, nullable=True, default=None
    )
    
    hand_secret_order: Mapped[int | None] = mapped_column(Integer, 
        nullable=True, default=None
    ) 
    
    set_id: Mapped[int | None] = mapped_column(
        Integer, nullable=True, index=True
    )

    # --- GAME RELATIONSHIP (One to Many) ---
    game_id: Mapped[int] = mapped_column(ForeignKey("game.id"))
    game: Mapped["Game"] = relationship(back_populates="cards")

    # --- PLAYER RELATIONSHIP (One to Many, nullable for cards in deck/discard)
    player_id: Mapped[int | None] = mapped_column(
        ForeignKey("player.id"), nullable=True
    )
    player: Mapped["Player"] = relationship(
        back_populates="cards"
    )  # 'cards' is the collection on Player