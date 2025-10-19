import asyncio
import json
import requests
import websockets

BASE_URL = "http://localhost:8000"
WS_BASE = "ws://localhost:8000/ws"

async def main():
    # 1️⃣ Crear partida
    print("📦 Creando partida...")
    res = requests.post(
        f"{BASE_URL}/games",
        json={"name": "Partida de prueba", "max_players": 2},
    )
    game = res.json()
    game_id = game.get("id", 1)
    print(f"✅ Partida creada: ID {game_id}")

    # 2️⃣ Agregar jugadores
    print("\n👥 Agregando jugadores...")

    player1 = requests.post(
        f"{BASE_URL}/player/?game_id={game_id}",
        json={"name": "pepa", "avatar_id": 2, "birthday": "2000-01-01"},
    ).json()

    player2 = requests.post(
        f"{BASE_URL}/player/?game_id={game_id}",
        json={"name": "carlos", "avatar_id": 3, "birthday": "1999-05-05"},
    ).json()

    print(f"Jugador 1: {player1}")
    print(f"Jugador 2: {player2}")

    # 3️⃣ Extraer tokens JWT
    token_p1 = player1.get("token")
    token_p2 = player2.get("token")
    
    if not token_p1 or not token_p2:
        print("❌ No se recibieron tokens JWT.")
        print(player1)
        print(player2)
        return
    

    # 4️⃣ Conectar websockets
    print("\n🔌 Conectando jugadores a WS...")

    async def ws_client(name, token):
        uri = f"{WS_BASE}/{token}"
        async with websockets.connect(uri) as ws:
            print(f"💬 [{name}] conectado al WS.")
            try:
                async for msg in ws:
                    print(f"[{name} WS] Mensaje: {msg}")
            except websockets.ConnectionClosed:
                print(f"❌ [{name}] WS cerrado.")

    ws_task1 = asyncio.create_task(ws_client("pepa", token_p1))
    ws_task2 = asyncio.create_task(ws_client("carlos", token_p2))

    await asyncio.sleep(2)  # Esperar a que se conecten ambos

    # 5️⃣ Iniciar partida con el host (jugador 1)
    print("\n🚀 Iniciando partida como host...")
    res = requests.post(
        f"{BASE_URL}/games/start",
        headers={"Authorization": f"Bearer {token_p1}"},
    )
    print(f"Respuesta: {res.status_code} {res.text}")

    # Mantener WS escuchando por un tiempo
    print("\n⏳ Manteniendo conexión WS por 10 segundos...")
    await asyncio.sleep(10)

    # Cancelar tareas WS
    print("🔌 Cerrando conexiones WS...")
    #await ws.close()

    ws_task1.cancel()
    ws_task2.cancel()
    print("✅ Script completado.")

if __name__ == "__main__":
    asyncio.run(main())