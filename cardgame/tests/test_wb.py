from fastapi.testclient import TestClient
from jose import jwt
from main import app  # Asegurate de importar tu FastAPI principal
from settings import SECRET_KEY, ALGORITHM

client = TestClient(app)

def create_token(player_id: int) -> str:
    """Helper para generar un token JWT válido para el test."""
    return jwt.encode({"player_id": player_id}, SECRET_KEY, algorithm=ALGORITHM)


def test_websocket_connection_and_broadcast():
    game_id = 1
    player1_token = create_token(player_id=101)
    player2_token = create_token(player_id=202)

    with client.websocket_connect(f"/games/ws/{player1_token}") as ws1:
        # Espera mensaje de conexión
        msg = ws1.receive_json()
        assert msg["event"] == "player_connected"
        assert msg["player_id"] == 101

        with client.websocket_connect(f"/games/ws/{player2_token}") as ws2:
            # player2 se conecta
            msg = ws2.receive_json()
            assert msg["event"] == "player_connected"
            assert msg["player_id"] == 202

            # player1 debería recibir notificación de player2 conectado
            msg = ws1.receive_json()
            assert msg["event"] == "player_connected"
            assert msg["player_id"] == 202

            # player2 envía un mensaje
            ws2.send_json({"text": "hola a todos"})
            msg = ws1.receive_json()
            assert msg["event"] == "chat_message"
            assert msg["sender"] == 202
            assert msg["message"]["text"] == "hola a todos"
