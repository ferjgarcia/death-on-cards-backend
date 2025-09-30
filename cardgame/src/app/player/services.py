"""Player Services."""

from app.player.dtos import Rol
from app.player.schemas import PlayerIn
from app.player.models import Player
from app.game.models import Game
from jose import jwt
from settings import SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_MINUTES
from datetime import datetime, timedelta, timezone


class PlayerService:
    """
    Service class for player-related operations.
    """
    def __init__(self, db):
        self.db = db
    
    def create_player(self, player_dto: PlayerIn, game_id: int = None, rol: Rol = None) -> Player:
        """
        Create a new player in the database and generate an authentication token.
        """
        is_host =  self.count_players_in_game(game_id) == 0

        new_player = Player(
            name=player_dto.name,
            avatar_id=player_dto.avatar_id,
            birthday=player_dto.birthday,
            game_id=game_id,
            is_host=is_host,
            rol=rol
        )
        self.db.add(new_player)
        self.db.commit()
        self.db.refresh(new_player)
        
        # --- Token Creation ---
        expires_delta = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        to_encode = {
            "sub": str(new_player.id),
            "game_id": new_player.game_id,
            "exp": datetime.now(timezone.utc) + expires_delta,
        }
        encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
        
        return new_player, encoded_jwt

    def count_players_in_game(self, game_id: int) -> int:
        """
        Count the number of players in a specific game.
        """
        return self.db.query(Player).filter(Player.game_id == game_id).count()
    
    def get_info_game(self, game_id: int) -> Game:
        """
        Retrieve game information along with its players.
        """
        game = self.db.query(Game).filter(Game.id == game_id).first()
        
        return game
    
    def create_response_game_state(self, game: Game, player_token: str) -> dict:
        """
        Create a response dictionary containing the game state and player token.
        """
        return {
            "id": game.id,
            "name": game.name,
            "status": game.status,
            "player": game.player,
            "token": player_token               
        }