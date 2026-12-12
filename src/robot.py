"""One lamp and its optional peripherals, independent of controller profiles."""
from contextlib import ExitStack

from .audio import Microphone, Speaker
from .body.lamp import Lamp
from .camera import Camera, DemoCamera, RealSense


class Robot:
    def __init__(self, *, body="simulated", camera=None, microphone=False, speaker=False):
        if body != "simulated":
            raise ValueError("Only the simulated body is supported")
        self.body = Lamp()
        if isinstance(camera, str):
            sources = {"demo": DemoCamera, "webcam": lambda: Camera(0), "realsense": RealSense}
            if camera not in sources:
                raise ValueError(f"Unknown camera {camera}")
            camera = sources[camera]()
        self.camera = camera
        self.microphone = Microphone() if microphone is True else microphone or None
        self.speaker = Speaker() if speaker is True else speaker or None
        self._stack = None

    def __enter__(self):
        if self._stack is not None:
            raise RuntimeError("Robot already open")
        with ExitStack() as stack:
            for device in (self.camera, self.microphone, self.speaker):
                if device is not None:
                    stack.enter_context(device.open())
            self._stack = stack.pop_all()
        return self

    def __exit__(self, *exc):
        stack, self._stack = self._stack, None
        try:
            self.body.freeze(motion=True, light=True)
        finally:
            stack.close()

    def execute(self, name, arguments):
        return self.body.execute(name, arguments)

    def state(self):
        return self.body.state()
