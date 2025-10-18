"""Cards Card."""

from sqlalchemy import Integer, String, Boolean, ForeignKey, DateTime
from sqlalchemy.orm import relationship, mapped_column, Mapped
from typing import List, TYPE_CHECKING
from app.models.db import Base # Asumiendo que esta es tu Base declarativa

# Evitar dependencias circulares: solo importar para type hinting
if TYPE_CHECKING:
    from app.game.models import Game
    from app.player.models import Player


class Card(Base):
    """
    Representa una instancia de una carta dentro de una partida específica.
    """
    __tablename__ = "card"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] =  mapped_column(String)
    type: Mapped[str] =  mapped_column(String)
    
    # --- PROPIEDADES ESPECÍFICAS DE LA PARTIDA ---
    ubication: Mapped[str] = mapped_column(String) 
    is_visible: Mapped[bool] = mapped_column(Boolean) 
    
    # --- Orden de la carta si está en el DECK ---
    deck_order: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    # --- Orden de la carta si está en el DISCARD-DECK ---
    discard_order: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None) 

    # --- RELACIÓN PARTIDA (1 a Muchos) ---
    game_id: Mapped[int] = mapped_column(ForeignKey("game.id"))
    game: Mapped["Game"] = relationship(back_populates="cards") 
    
    # --- RELACIÓN JUGADOR (1 a Muchos) ---
    player_id: Mapped[int | None] = mapped_column(ForeignKey("player.id"), nullable=True)
    player: Mapped["Player"] = relationship(back_populates="cards") # 'cards' es la colección en Player
    
    #def __repr__(self) -> str:
    #    return f"Card(id={self.id}, name='{self.name}', game_id={self.game_id}, ubication='{self.ubication}')"



