import asyncio
import json
import secrets
import threading
import time

import cv2


class Camera:
    def __init__(self, client):
        self.client = client
        self.current = None
        self.sequence = 0
        self.epoch = secrets.token_hex(8)
        self.closed = threading.Event()
        self.cached = {}
        self.lock = asyncio.Lock()

    def update(self, image):
        self.sequence += 1
        self.current = self.sequence, time.monotonic(), image

    def capture(self, device):
        while not self.closed.is_set():
            camera = cv2.VideoCapture(device)
            try:
                camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                while not self.closed.is_set():
                    ok, image = camera.read()
                    if not ok:
                        break
                    self.update(image)
            finally:
                camera.release()
            self.closed.wait(2)

    @staticmethod
    def encode(image, width, quality):
        height, original = image.shape[:2]
        if original > width:
            image = cv2.resize(image, (width, round(height * width / original)))
        ok, data = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])
        return data.tobytes() if ok and data.size <= 262144 else b""

    async def snapshot(self, msg):
        data = json.loads(msg.data or b"{}")
        deadline = time.monotonic() + min(0.5, data.get("wait_ms", 0) / 1000)
        after = data.get("after_seq") if data.get("after_epoch") == self.epoch else None
        if data.get("fresh"):
            after = self.sequence
        while self.sequence == after and time.monotonic() < deadline:
            await asyncio.sleep(0.01)
        async with self.lock:
            current = self.current
            if not current:
                return await msg.respond(b"")
            seq, captured, image = current
            if seq == after or time.monotonic() - captured > 0.5:
                return await msg.respond(b"")
            profile = (320, 45) if data.get("profile") == "preview" else (640, 84)
            if profile not in self.cached or self.cached[profile][0] != seq:
                result = await asyncio.to_thread(self.encode, image, *profile)
                self.cached[profile] = seq, result
            payload = self.cached[profile][1]
            headers = dict(epoch=self.epoch, sequence=str(seq), captured=str(captured))
            await self.client.publish(msg.reply, payload, headers=headers)
