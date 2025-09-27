from app.game.dtos import CreateGame, CreateGameRequestDTO, CreateGameResponseDTO, GameStatus

def to_domain(dto: CreateGameRequestDTO) -> CreateGame:
    """Convierte un DTO de request a modelo de dominio"""
    
    try:
        max_players_int = int(dto.maxplayer)
    except ValueError:
        raise ValueError("maxplayer debe ser un número entero válido (string convertible a int).")

    return CreateGame(
        name=dto.partyname,
        is_public=True,  
        max_players=max_players_int,
        status=GameStatus.CREATED
    )

def to_response(game_id: int) -> CreateGameResponseDTO:
    """Convierte a DTO de response"""
    return CreateGameResponseDTO(party_id=game_id)
    
    
