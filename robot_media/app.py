import asyncio
import os

import nats

from .audio import AudioRouter
from .bus import MediaBus
from .camera import Camera
from .devices import open_devices
from .sessions import Sessions


async def serve(client, mode, instance):
    router = AudioRouter()
    camera = Camera(client)
    sessions = Sessions(camera, router)
    bus = MediaBus(client, instance, camera, router, sessions)
    device = os.getenv("ROBOT_CAMERA", "0") if mode == "hardware" else None
    audio = os.getenv("ROBOT_AUDIO", mode) == "hardware"
    with open_devices(camera, router, device, audio):
        async with await asyncio.start_server(router.connect, "127.0.0.1", 0) as server:
            await bus.subscribe(server.sockets[0].getsockname()[1], mode == "simulation")
            player = asyncio.create_task(router.playback())
            try:
                await sessions.maintain()
            finally:
                player.cancel()
                await asyncio.gather(player, return_exceptions=True)
                router.switch(None)
                await sessions.close_all()


async def main():
    client = await nats.connect(os.environ["ROBOT_BUS_URL"], max_reconnect_attempts=-1)
    try:
        await serve(client, os.getenv("ROBOT_MODE", "offline"), os.getenv("ROBOT_INSTANCE", "local"))
    finally:
        await client.close()
