import asyncio
import secrets
import struct
from collections import deque


class AudioRouter:
    def __init__(self):
        self.owner = None
        self.epoch = 0
        self.microphone = deque(maxlen=3)
        self.voice = None
        self.speaker = None
        self.ticket = None
        self.output = asyncio.Queue(6)

    def switch(self, owner):
        self.epoch += 1
        self.owner = owner
        self.microphone.clear()
        self.ticket = None
        while not self.output.empty():
            self.output.get_nowait()
        if self.voice:
            self.voice.close()

    def capture(self, data):
        if self.owner:
            self.microphone.append(data)
            return
        if self.voice and not self.voice.is_closing():
            if self.voice.transport.get_write_buffer_size() < 6400:
                self.voice.write(data)

    def read_microphone(self, owner):
        if self.owner != owner or not self.microphone:
            return bytes(640)
        return self.microphone.popleft()

    def play(self, data):
        if self.output.full():
            self.output.get_nowait()
        self.output.put_nowait(data)

    async def playback(self):
        while True:
            data = await self.output.get()
            if self.speaker:
                await asyncio.to_thread(self.speaker.write, data)

    async def connect(self, reader, writer):
        try:
            token = await asyncio.wait_for(reader.readexactly(32), 2)
            if self.owner or self.voice or not self.ticket or not secrets.compare_digest(token, self.ticket):
                return
            self.ticket = None
            self.voice = writer
            epoch = self.epoch
            while epoch == self.epoch:
                (size,) = struct.unpack(">H", await reader.readexactly(2))
                if not 0 < size <= 960 or size % 2:
                    return
                data = await reader.readexactly(size)
                if epoch == self.epoch:
                    self.play(data)
        except (ConnectionError, asyncio.IncompleteReadError, asyncio.TimeoutError):
            pass
        finally:
            if self.voice is writer:
                self.voice = None
            writer.close()
