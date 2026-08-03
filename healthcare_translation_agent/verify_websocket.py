import asyncio
import websockets


async def main() -> None:
    try:
        async with websockets.connect('ws://127.0.0.1:8000/ws/audio') as websocket:
            print('connected')
            await websocket.send(b'hello')
            await asyncio.sleep(0.1)
            await websocket.close()
            print('closed')
    except Exception as exc:
        print(type(exc).__name__, exc)


asyncio.run(main())
