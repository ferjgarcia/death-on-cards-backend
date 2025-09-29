from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends
from sqlalchemy.orm import Session
from app.models.db import get_db 
from app.websocket.manager import websocket_manager  # Administrador que gestiona las conexiones de WebSocket (conectar, desconectar, enviar mensajes)
from app.game.services import GameService 
import logging 

logger = logging.getLogger(__name__)                                       # Cree un logger para poder debuger cosas raras

websocket_router = APIRouter()                                             # Router para definir las rutas del ws


# funcion que me devuelve la instancia de game service que hicieron los chicos que tiene todas las funcionalidades del game hasta el momento
def get_game_service(db: Session = Depends(get_db)) -> GameService:  
    """Dependency to get GameService instance."""                        
    return GameService(db)                                                 # Retorna una instancia de gameservice de nuestra bd

@websocket_router.websocket("/ws/game/{game_id}")                          # ruta del ws -> /ws/game/<id>
async def websocket_endpoint(                                              # Función asincrónica que maneja las conexiones WebSocket
    websocket: WebSocket,                                                  # Objeto que representa la conexión WebSocket con el cliente
    game_id: int,                                                          # ID del juego (viene de la URL)
    db: Session = Depends(get_db)                                          # Sesión de base de datos inyectada automáticamente
):
    """
    WebSocket endpoint for real-time game updates.                  
    Clients connect to this endpoint to receive live updates about game state changes.
    """
    game_service = GameService(db)  # Creamos un game service para poder consultar o actualizar los  datos del juego en la BD
    
    # Verify that the game exists before accepting the connection
    try:
        # no podia obtener el game a traves del token, asi que cree una funciona que me de el id de un juego (esta en game/services)
        game = game_service.get_game_by_id(game_id)
        if not game:
            # Si no encontramos ninguna partida cierro el ws (no se si est abien cerrarlo)
            await websocket.close(code=4004, reason="Game not found")
            return
    except Exception as e:
        # En caso de algo raro, registro la exepcion en el logger que cree antes y cierro el ws
        logger.error(f"Error verifying game {game_id}: {e}")
        await websocket.close(code=4000, reason="Server error")
        return
    
    # si todo salio bien (el juego existe y no hay ningun error [no entra en el excepcion])
    # abrimos la conexion del ws,
        # - por ahora la forma de distinguir un ws es por el id de la aprtida, es decir hay una conexion de ws por cada partida 
        # - por ahora el ws se abre cuando es redirigido al lobby page (esto lo manejo en el front) 
        # - cuando alguienc rea una aprtida, se lo redirigie al lobby pag en la vista de  host, ahi se abre la comunicacion con el ws, luego de que el localstorage le paso toda lainfo que necesitaba 
    await websocket_manager.connect(websocket, game_id)
    
    try:
        # Send initial game state
        try:
            # Esto no pude hacerlo andar con el token, pero bueno lo obtengo por el id
            initial_game_state = game_service.get_info_game(game_id)

            # Si pude obtener la info de la partida entonces envio un msj al ws con el estado del juego 
            if initial_game_state:
                await websocket_manager.send_personal_message(
                    f'{{"type": "initial_state", "game_state": {initial_game_state.model_dump_json()}}}',
                    websocket
                )
        except Exception as e:
            logger.error(f"Error sending initial state: {e}")
        
        # La magia del websocket, el while true para mantener la conexion activa
        while True:
            try:
                # aca esperamos a recibir un mensaje y usamos el logger para registrar la info
                data = await websocket.receive_text()
                logger.info(f"Received message from client in game {game_id}: {data}")
                
                # envio una confirmaicon de que recibi el mensaje
                await websocket_manager.send_personal_message(
                    '{"type": "ack", "message": "Message received"}', 
                    websocket
                )
                
            except WebSocketDisconnect:
                # si el que esta escuchadno el ws se desconecta, rompemos el while true
                break
            except Exception as e:
                logger.error(f"Error in websocket loop: {e}")
                break
                
    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected from game {game_id}")
    except Exception as e:
        logger.error(f"Unexpected error in websocket connection: {e}")
    finally:
        websocket_manager.disconnect(websocket, game_id)



# ===================================================================================================
# ESTO NO ES NECESARIO, PERO SI EN LA URL PONEN /ws/status ven info sobre los ws
# ELIMINAR ESTO SI QUIEREN, LO USE PORQUE VER LA INFO DE LOS WS EN LA TEMRINAL ERA UN PERNO Y LE PEDI AL CHAT QUE ME HAGA ESTO PARA VERLO EN EL BROWSERR

# Pero bueno  lo que hace es agarrar y pedir los ids de las aprtidas que tienen un ws abierto activo, y en el for recorre cada partida y guarda el id  y la cantidad de ws que hay activos, porque al principio se creaba una conexion ws por cada jugador 
@websocket_router.get("/ws/status")
async def websocket_status():
    """
    Debug endpoint to check WebSocket connections status.
    Returns information about active connections.
    """
    active_games = websocket_manager.get_all_games_with_connections()
    status = {}
    
    for game_id in active_games:
        status[f"game_{game_id}"] = {
            "game_id": game_id,
            "active_connections": websocket_manager.get_connection_count(game_id)
        }
    
    return {
        "active_games": len(active_games),
        "games": status,
        "total_connections": sum(websocket_manager.get_connection_count(gid) for gid in active_games)
    }