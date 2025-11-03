#backend/cardgame/src/app/game

"""Game Services."""
from app.game.models import Game
from app.player.models import Player
from app.card.models import Card
from typing import List
from app.game.dtos import ListGameDTO
from sqlalchemy import func
from fastapi import HTTPException
from datetime import date
import calendar
from app.game.constants import AGATHA_BIRTHDAY
from app.websocket.manager import websocket_manager
from app.player.schemas import PlayerStatus
from app.card.services import CardService
from app.card.schemas import SetSchema
from collections import defaultdict

class GameService:
    """Handles business logic related to Game entities."""
    def __init__(self, db):
        self.db = db
    
    def get_games_with_host(self, min_players: int) -> List[ListGameDTO]:
        query = (
            self.db.query(
                Game,
                func.count(Player.id).label("num_players") 
            )
            .outerjoin(Player, Game.id == Player.game_id)  
            .group_by(Game.id)                            
            .having(func.count(Player.id) >= min_players) 
        )

        results = query.all()
        # tables (Game, num_players)
        return [
            ListGameDTO(
                id=g.id,
                name=g.name,
                is_public=g.is_public,
                num_players=num_players,
                max_players=g.max_players,
                status=g.status,
            )
            for g, num_players in results
        ]
        
    def create_game(self, name: str, max_players: int) -> int:
        """
        Creates a new Game entry in the database.
        
        Initializes num_players to 0, which the test expected.
        """
        game = Game(
            name=name,
            max_players=max_players,
            status = "CREATED",
        )
        
        # Add to session and commit to get the ID
        self.db.add(game)
        self.db.commit()
        self.db.refresh(game)
        
        # Return the ID of the newly created game
        return game.id
        
    def start_game(self, game_id: int, player_id: int):
        game = self.db.query(Game).filter(Game.id == game_id).first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")

        player = self.db.query(Player).filter(Player.id == player_id, Player.game_id == game_id).first()
        if not player:
            raise HTTPException(status_code=404, detail="Player not found in this game")

        if not player.is_host:
            raise HTTPException(status_code=403, detail="Only the host can start the game")

        if game.status != "CREATED":
            raise HTTPException(status_code=409, detail="Game already started or finished")

        game.status = "IN_PROGRESS"
        self.db.commit()
        self.db.refresh(game) 

        return game
    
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
    
    def create_response_game_current_state(self, game: Game, player: Player) -> dict:
        """
        Create a response dictionary containing the current game state without player token.
        """
        players_list = []
        for p in game.player:
            sets_by_id = defaultdict(list)
            for card in p.cards:
                if card.ubication == "SET" and card.set_id is not None:
                    sets_by_id[card.set_id].append(card)
    
            sets_list = [
                {
                    "set_id": set_id,
                    "cards": [
                        SetSchema.model_validate({"id": c.id, "name": c.name})
                        for c in cards
                    ]
                }
                for set_id, cards in sets_by_id.items()
            ]

            players_list.append({
                "id": p.id,
                "name": p.name,
                "is_host": p.is_host,
                "avatar_id": p.avatar_id,
                "sets": sets_list  
            })

        actor_hand_cards = [c for c in player.cards if c.ubication == "HAND"]
        actor_secret_cards = [c for c in player.cards if c.ubication == "SECRET"]
    
        card_service = CardService(self.db)
        deck_count_data = card_service.get_deck_count(game.id)
        deck_count = deck_count_data.get("deck_count")
        top_discard_data = card_service.get_top_discard(game.id)
        discard_pile = top_discard_data.get("last_discard", []) or []
        top_discard_card = discard_pile[0] if discard_pile else None
        
        return {
            "num_players": len(game.player),
            "players": players_list, 
            "current_turn_player": {
                "id": game.current_turn,
                "name": next((p.name for p in game.player if p.id == game.current_turn), None)
            } if game.current_turn else None,
            "actor_hand_cards": actor_hand_cards,
            "actor_secret_cards": actor_secret_cards,
            "top_discard_card": top_discard_card,
            "deck_count": deck_count,
        }

    def create_first_turn(self, game: Game) -> Game:
        """
        Randomly select the first player to take a turn in the game.
        """

        best_player = None
        
        target_date = AGATHA_BIRTHDAY.timetuple().tm_yday
        min_difference = float('inf')
        
        for player in game.player:
            if player.birthday:
                player_day_of_year = player.birthday.timetuple().tm_yday
                
                # Calculate the days in the year of the player's birthday
                # This makes the calculation always accurate
                days_in_year = 366 if calendar.isleap(player.birthday.year) else 365
                
                # Calculate the direct difference
                direct_difference = abs(player_day_of_year - target_date)
                
                # The actual difference is the shorter: the direct difference or the one that goes around the year
                difference = min(direct_difference, days_in_year - direct_difference)
                
                if difference < min_difference:
                    min_difference = difference
                    best_player = player
        
        game.current_turn = best_player.id
        self.db.commit()
        self.db.refresh(game)

        return game

    def end_turn(self, game_id: int, player_id: int):
        """
        Finalizes the current player's turn and passes it to the next player in the game, proceeding cyclically based on ascending player ID.
        """
        
        game = self.db.query(Game).filter(Game.id == game_id).first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")

        if game.status != "IN_PROGRESS":
            raise HTTPException(status_code=409, detail="Game not active")

        player_ids = [p.id for p in game.player]
        if player_id not in player_ids:
            raise HTTPException(status_code=403, detail="Player not in this game")

        if game.current_turn != player_id:
            raise HTTPException(status_code=403, detail="Not your turn")

        ordered_players = sorted(game.player, key=lambda p: p.id)
        current_index = next(i for i, p in enumerate(ordered_players) if p.id == player_id)

        next_index = (current_index + 1) % len(ordered_players)
        next_player = ordered_players[next_index]

        game.current_turn = next_player.id
        self.db.commit()
        self.db.refresh(game)

        return next_player
        
    async def check_and_finish_game(self, game: Game):
        """Check if the regular deck is empty except for 'Murderer escapes!', and end the game."""
        from app.card.models import Card

        remaining_cards = self.db.query(Card).filter(
            Card.game_id == game.id,
            Card.ubication == "DECK"
        ).all()

        if len(remaining_cards) == 1 and remaining_cards[0].name.lower() in [
            "murderer escapes!"
        ]:
            game.status = "FINISHED"
            self.db.commit()
            self.db.refresh(game)

            from app.websocket.manager import websocket_manager
            await websocket_manager.broadcast_to_game(
                {
                    "type": "notify",
                    "description": "game_finished",
                    "game_id": game.id,
                    "status": "FINISHED",
                    "winner": "MURDERER"
                },
                game.id
            )
        

            return True  
        return False  
