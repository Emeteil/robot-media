import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import cv2
import numpy as np
from aiortc import RTCConfiguration, RTCPeerConnection, RTCSessionDescription

from robot_media.audio import AudioRouter
from robot_media.camera import Camera
from robot_media.sessions import Sessions


def test_snapshot_is_independent_of_preview():
    async def run():
        client = SimpleNamespace(publish=AsyncMock())
        camera = Camera(client)
        camera.update(np.zeros((480, 640, 3), dtype=np.uint8))
        for profile, width in ((b'{"profile":"preview"}', 320), (b"{}", 640)):
            await camera.snapshot(SimpleNamespace(data=profile, reply="image"))
            result = client.publish.await_args.args[1]
            assert cv2.imdecode(np.frombuffer(result, np.uint8), 1).shape[1] == width
        camera.current = (1, 0, None)
        response = AsyncMock()
        await camera.snapshot(SimpleNamespace(data=b"{}", respond=response))
        response.assert_awaited_once_with(b"")

    asyncio.run(run())


def test_duplex_and_exclusive_operator():
    async def run():
        router = AudioRouter()
        sessions = Sessions(Camera(None), router)
        peer = RTCPeerConnection(RTCConfiguration(iceServers=[]))
        tracks = []
        peer.on("track", tracks.append)
        peer.addTransceiver("audio", direction="sendrecv")
        peer.addTransceiver("video", direction="recvonly")
        try:
            await peer.setLocalDescription(await peer.createOffer())
            offer = dict(session="first", audio=True, sdp=peer.localDescription.sdp)
            answer = await sessions.offer(offer)
            await peer.setRemoteDescription(RTCSessionDescription(**answer))
            assert {track.kind for track in tracks} == {"audio", "video"}
            await asyncio.wait_for(asyncio.gather(*(track.recv() for track in tracks)), 5)
            assert router.owner == "first"
            assert await sessions.offer(dict(offer, session="second")) == {"error": "busy"}
            router.play(bytes(640))
        finally:
            await sessions.close("first")
            await peer.close()
        assert router.owner is None
        assert router.output.empty()

    asyncio.run(run())


def test_microphone_does_not_repeat_or_cross_sessions():
    router = AudioRouter()
    router.switch("a")
    router.capture(b"a" * 640)
    assert router.read_microphone("b") == bytes(640)
    assert router.read_microphone("a") == b"a" * 640
    assert router.read_microphone("a") == bytes(640)
    for index in range(1, 5):
        router.capture(bytes([index]) * 640)
    assert router.read_microphone("a") == bytes([2]) * 640
    router.switch("b")
    assert router.read_microphone("b") == bytes(640)
