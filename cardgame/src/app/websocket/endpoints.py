"""WebSocket Endpoints."""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from app.websocket.manager import websocket_manager as manager
from jose import JWTError
from app.websocket.services import TokenService
import logging

logger = logging.getLogger(__name__)                                       # Cree un logger para poder debuger cosas raras

token_service = TokenService()

websocket_router = APIRouter()  

@websocket_router.websocket("/ws/{player_token}")
async def websocket_endpoint(
    websocket: WebSocket,
    player_token: str
):
    """
    Maneja la conexión WebSocket, validando el token antes de conectar.
    """
    # --- Bloque de Autenticación ---
    try:
        # 1. Decodificar y validar la firma y expiración del token
        payload = token_service.decode_access_token(player_token)
        
        # Usamos 'sub' como es el estándar para el ID del sujeto (jugador)
        player_id = payload.get("sub") 
        game_id = payload.get("game_id")
        
        # 2. Verificar que el token contenía los datos necesarios
        if player_id is None or game_id is None:
            # Cerramos la conexión si el token es válido pero no tiene los datos esperados
            await websocket.close(code=4001)
            return

    except JWTError:
        # Si el token es inválido (mala firma, expirado, etc.), cerramos la conexión
        await websocket.close(code=4001)
        return

    await manager.connect(websocket, game_id, player_id)

    # Notifica a todos que un nuevo jugador se ha conectado

    try:
        # Mantiene la conexión abierta para escuchar mensajes del cliente
        while True:
            data = await websocket.receive_json() 
            await manager.broadcast_to_game(
                message={"event": "chat_message", "sender": player_id, "message": data},
                game_id=game_id
            )

    except WebSocketDisconnect:
        # Si el cliente se desconecta, se limpia la conexión
        await manager.broadcast_to_game(
            message={"event": "player_disconnected", "player_id": player_id},
            game_id=game_id 
        )
        manager.disconnect(game_id, player_id) #borre al input websocket
        
        
# curl -X POST "http://localhost:8000/player/?game_id=1" -H  "accept: application/json" -H  "Content-Type: application/json" -d '{"name":"pepito","avatar_id":0, "birthday":"2000-01-01"}'

#curl -X POST "http://localhost:8000/player/?game_id=1" -H  "accept: application/json" -H  "Content-Type: application/json" -d '{"name":"peppa","avatar_id":0, "birthday":"2000-01-01"}'

# curl -X POST "http://127.0.0.1:8000/games" -H "Content-Type: application/json" -d '{"name":"LOSDEBACKEND","max_players":6}'
#(venv) bluehat@bluehat:~/Documentos/ing-software/new_backend_integrated/backend_integrated/backend/cardgame$ curl -X POST "http://127.0.0.1:8000/games" -H "Content-Type: application/json" -d '{"name":"LOSDEBACKEND","max_players":6}'
#{"game_id":1,"max_players":6,"name":"LOSDEBACKEND"}(venv) 
#curl -X GET "http://127.0.0.1:8000/games"


#WS
# websocat ws://localhost:8000/ws/eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxIiwiZ2FtZV9pZCI6MSwiZXhwIjoxNzU5MjQ5NTg5fQ.XdGY67ESm_t2K-z8eZfrUhzF1FYuRHsz3l2ntpUChN8

#{"msg": "Fer"}

# curl -L https://github.com/vi/websocat/releases/latest/download/websocat.x86_64-unknown-linux-musl -o websocat
# chmod +x websocat
# sudo mv websocat /usr/local/bin/

# PROBA SIN PONER GAMES Y EL FUCK