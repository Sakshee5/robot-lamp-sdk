"""One lamp and its optional peripherals, independent of controller profiles."""
from contextlib import ExitStack, contextmanager
from time import monotonic

from .audio import Microphone, Speaker
from .body.aiming import Calibration
from .body.lamp import Lamp
from .camera import Camera, RealSense, Snapshot


def _audio(device, driver):
    if isinstance(device, dict):
        return driver(**device)
    return driver() if device is True else device or None


class Robot:
    def __init__(self, *, body="simulated", camera=None, camera_options=None,
                 microphone=False, speaker=False, clock=monotonic, calibration=Calibration()):
        if body not in ("simulated", None):
            raise ValueError("Only the simulated body is supported")
        self.body = Lamp(clock, calibration=calibration) if body else None
        if isinstance(camera, str):
            sources = {"webcam": Camera, "realsense": RealSense}
            if camera not in sources:
                raise ValueError(f"Unknown camera {camera}")
            camera = sources[camera](**(camera_options or {}))
        elif camera_options:
            raise ValueError("Camera options require a camera type")
        self.camera = camera
        self.microphone = _audio(microphone, Microphone)
        self.speaker = _audio(speaker, Speaker)
        self._stack = None

    @contextmanager
    def open_device(self, name):
        """Allow use of a single device without opening the other peripherals."""
        device = getattr(self, name)
        if name == "body":
            try:
                yield device
            finally:
                device.freeze(motion=True, light=True)
        else:
            with device.open():
                yield device

    def __enter__(self):
        if self._stack is not None:
            raise RuntimeError("Robot already open")
        with ExitStack() as stack:
            for name in ("body", "camera", "microphone", "speaker"):
                if getattr(self, name) is not None:
                    stack.enter_context(self.open_device(name))
            self._stack = stack.pop_all()
        return self

    def __exit__(self, *exc):
        stack, self._stack = self._stack, None
        stack.close()

    def start(self, name, arguments=None):
        """Start a lamp action and return its native pollable, cancellable handle."""
        if self.body is None:
            raise RuntimeError("No lamp body configured")
        return self.body.start(name, {} if arguments is None else arguments)

    def execute(self, name, arguments=None):
        """Start a lamp capability and return a receipt including duration_s."""
        return self.start(name, arguments).receipt

    def capture_frame(self, frame=None):
        """Capture a timestamped snapshot, or encode a caller-supplied image."""
        if frame is not None:
            return Snapshot(frame)
        if self.camera is None:
            raise RuntimeError("No camera configured")
        timestamp, frame = self.camera.latest_frame()
        return Snapshot(frame, timestamp=timestamp)

    def state(self):
        return self.body.state()
