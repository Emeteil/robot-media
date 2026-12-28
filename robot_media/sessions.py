import asyncio
import json
import time

import av
from aiortc import RTCConfiguration, RTCPeerConnection, RTCSessionDescription
from aiortc.mediastreams import MediaStreamError

from .tracks import Microphone, Video


class Sessions:
    def __init__(self, camera, router):
        self.camera = camera
        self.router = router
        self.sessions = {}

    async def maintain(self):
        while True:
            for key, (peer, last) in list(self.sessions.items()):
                if peer.connectionState in ("failed", "closed") or time.monotonic() - last > 9:
                    await self.close(key)
            await asyncio.sleep(1)

    async def close_all(self):
        for key in list(self.sessions):
            await self.close(key)

    async def incoming(self, track, key):
        resample = av.AudioResampler(format="s16", layout="mono", rate=24000)
        while key in self.sessions:
            try:
                frame = await track.recv()
            except MediaStreamError:
                break
            if self.router.owner == key:
                for output in resample.resample(frame):
                    self.router.play(output.to_ndarray().tobytes())

    async def close(self, key):
        session = self.sessions.pop(key, None)
        if self.router.owner == key:
            self.router.switch(None)
        if session:
            await session[0].close()

    async def offer(self, data):
        key = data["session"]
        if key in self.sessions or len(self.sessions) >= 4:
            return {"error": "busy"}
        pc = RTCPeerConnection(RTCConfiguration(iceServers=[]))
        self.sessions[key] = [pc, time.monotonic()]

        @pc.on("track")
        def receive(track):
            if track.kind == "audio":
                asyncio.create_task(self.incoming(track, key))

        try:
            await pc.setRemoteDescription(RTCSessionDescription(sdp=data["sdp"], type="offer"))
            pc.addTrack(Video(self.camera))
            if data.get("audio"):
                if self.router.owner:
                    await self.close(key)
                    return {"error": "busy"}
                self.router.switch(key)
                pc.addTrack(Microphone(self.router, key))
            await pc.setLocalDescription(await pc.createAnswer())
            return {"type": "answer", "sdp": pc.localDescription.sdp}
        except Exception:
            await self.close(key)
            raise

    async def signal(self, msg):
        try:
            data = json.loads(msg.data)
            key = data["session"]
            if data["action"] == "offer":
                result = await self.offer(data)
            elif data["action"] == "close":
                await self.close(key)
                result = {"ok": True}
            elif key in self.sessions:
                self.sessions[key][1] = time.monotonic()
                result = {"ok": True}
            else:
                result = {"error": "expired"}
        except Exception:
            result = {"error": "invalid_offer"}
        await msg.respond(json.dumps(result).encode())
