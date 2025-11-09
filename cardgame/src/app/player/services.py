"""Player Services."""

from app.player.dtos import Rol
from app.player.schemas import PlayerIn
from app.player.models import Player
from jose import jwt
from settings import SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_MINUTES
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException


class PlayerService:
    """
    Service class for player-related operations.
    """

    def __init__(self, db):
        self._db = db

    def _get_player(self, player_id: int) -> Player:
        """Internal helper to fetch a player or raise 404."""
        player = self._db.query(Player).filter(Player.id == player_id).first()
        if not player:
            raise HTTPException(status_code=404, detail="Player not found")
        return player

    def _all_secret_cards_visible(self, player: Player) -> bool:
        """
        Returns True only if the player has at least one SECRET card and all of them are visible.
        If the player has no SECRET cards, returns False (cannot be in disgrace without secrets).
        """
        secret_cards = [card for card in player.cards if card.type == "SECRET"]
        if not secret_cards:
            return False
        return all(card.is_visible is True for card in secret_cards)

    def create_player(
        self, player_dto: PlayerIn, game_id: int = None, rol: Rol = None
    ) -> Player:
        """
        Create a new player in the database
        and generate an authentication token.
        """
        is_host = self.count_players_in_game(game_id) == 0

        new_player = Player(
            name=player_dto.name,
            avatar_id=player_dto.avatar_id,
            birthday=player_dto.birthday,
            game_id=game_id,
            is_host=is_host,
            rol=rol,
        )
        self._db.add(new_player)
        self._db.commit()
        self._db.refresh(new_player)

        # --- Token Creation ---
        expires_delta = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        to_encode = {
            "sub": str(new_player.id),
            "game_id": new_player.game_id,
            "exp": datetime.now(timezone.utc) + expires_delta,
        }
        encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

        return new_player, encoded_jwt

    def get_info_player(self, player_id: int) -> Player:
        """
        Retrieve player information by player ID.
        """
        player = self._db.query(Player).filter(Player.id == player_id).first()

        return player

    def count_players_in_game(self, game_id: int) -> int:
        """
        Count the number of players in a specific game.
        """
        return self._db.query(Player).filter(Player.game_id == game_id).count()

    def get_attribute_player(self, player_id: int, attribute: str):
        """
        Get a specific attribute of a player.
        """
        player = self._get_player(player_id)
        if not hasattr(player, attribute):
            raise HTTPException(
                status_code=400, detail=f"Attribute '{attribute}' not found"
            )
        return getattr(player, attribute)

    def is_fallen_disgrace_social(self, game_id: int, player_id: int) -> bool:
        """
        Returns whether a player is in a state of social disgrace.
        """
        player = self._get_player(player_id)

        if not game_id:
            # Invalid input rather than missing resource
            raise HTTPException(status_code=400, detail="Game ID is required")

        if player.is_disgrace_social:
            return True
        
        # Enter disgrace only if all secret cards are visible and there is at least one
        if self._all_secret_cards_visible(player):
            player.is_disgrace_social = True
            self._db.commit()
            self._db.refresh(player)

        return player.is_disgrace_social

    def is_left_disgrace_social(self, player_id: int) -> bool:
        """
        Verify if a player has left the disgrace social state.
        Returns True if the method transitioned the player OUT of disgrace in this call,
        False otherwise.
        """
        player = self._get_player(player_id)

        if not player.is_disgrace_social:
            return False

        # Leave disgrace if not all secret cards are visible anymore
        if not self._all_secret_cards_visible(player):
            player.is_disgrace_social = False
            self._db.commit()
            self._db.refresh(player)
            return True

        return False
