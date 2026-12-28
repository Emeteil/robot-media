import asyncio
import json
import secrets
import time

import cv2
import numpy as np


class MediaBus:
    def __init__(self, client, instance, camera, router, sessions):
        self.client = client
        self.prefix = f"robot.{instance}.v1."
        self.camera = camera
        self.router = router
        self.sessions = sessions

    async def issue_ticket(self, msg):
        if self.router.owner or self.router.voice:
            return await msg.respond(b"{}")
        ticket = secrets.token_hex(16)
        self.router.ticket = ticket.encode()
        await msg.respond(json.dumps(dict(port=self.port, ticket=ticket)).encode())

    async def virtual_frame(self, msg):
        image = await asyncio.to_thread(cv2.imdecode, np.frombuffer(msg.data, np.uint8), cv2.IMREAD_COLOR)
        if image is not None:
            self.camera.update(image)

    async def status(self, msg):
        frame = self.camera.current
        age = time.monotonic() - frame[1] if frame else None
        state = dict(last_frame_age=age, frame_available=age is not None and age <= 0.5)
        await msg.respond(json.dumps(state).encode())

    async def subscribe(self, port, simulation):
        self.port = port
        handlers = {
            "media.audio": self.issue_ticket,
            "media.signal": self.sessions.signal,
            "camera.snapshot": self.camera.snapshot,
            "camera.status": self.status,
        }
        if simulation:
            handlers["sim.frame"] = self.virtual_frame
        for topic, handler in handlers.items():
            await self.client.subscribe(self.prefix + topic, cb=handler)
