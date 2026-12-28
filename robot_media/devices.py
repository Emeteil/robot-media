import asyncio
import threading
from contextlib import ExitStack, contextmanager


@contextmanager
def open_devices(camera, router, camera_device, enable_audio):
    with ExitStack() as stack:
        if camera_device is not None:
            device = int(camera_device) if camera_device.isdigit() else camera_device
            worker = threading.Thread(target=camera.capture, args=(device,), daemon=True)
            worker.start()
            stack.callback(worker.join, 2)
            stack.callback(camera.closed.set)
        if enable_audio:
            import sounddevice as sd

            loop = asyncio.get_running_loop()

            def capture(data, frames, timing, status):
                loop.call_soon_threadsafe(router.capture, bytes(data))

            output = sd.RawOutputStream(samplerate=24000, channels=1, dtype="int16")
            router.speaker = stack.enter_context(output)
            microphone = sd.RawInputStream(
                samplerate=16000, channels=1, dtype="int16", blocksize=320, callback=capture
            )
            stack.enter_context(microphone)
        yield
