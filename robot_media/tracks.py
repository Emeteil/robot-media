import asyncio
import time
from fractions import Fraction

import av
import cv2
import numpy as np
from aiortc import AudioStreamTrack, VideoStreamTrack


class Video(VideoStreamTrack):
    def __init__(self, camera):
        super().__init__()
        self.camera = camera

    async def recv(self):
        await asyncio.sleep(1 / 15)
        current = self.camera.current
        if not current or time.monotonic() - current[1] > 0.5:
            image = np.zeros((480, 640, 3), dtype=np.uint8)
            cv2.putText(image, "NO SIGNAL", (160, 240), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (210, 210, 210), 2)
        else:
            image = current[2]
        frame = av.VideoFrame.from_ndarray(image, format="bgr24")
        frame.pts = int(time.monotonic() * 90000)
        frame.time_base = Fraction(1, 90000)
        return frame


class Microphone(AudioStreamTrack):
    def __init__(self, router, owner):
        super().__init__()
        self.router = router
        self.owner = owner
        self.pts = 0

    async def recv(self):
        await asyncio.sleep(0.02)
        data = self.router.read_microphone(self.owner)
        frame = av.AudioFrame(format="s16", layout="mono", samples=320)
        frame.planes[0].update(data)
        frame.sample_rate = 16000
        frame.pts = self.pts
        frame.time_base = Fraction(1, 16000)
        self.pts += 320
        return frame
