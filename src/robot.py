"""One robot with a shared command catalog and independently configurable drivers."""
from contextlib import ExitStack, contextmanager
from threading import Lock, RLock
from time import monotonic

from .audio import Microphone, Speaker
from .body.aiming import Calibration
from .body.lamp import Lamp
from .camera import Camera, RealSense, Snapshot
from .capabilities.registry import robot_capabilities


def _audio(device, driver):
    if isinstance(device, dict):
        return driver(**device)
    return driver() if device is True else device or None


_UNCLAIMED = object()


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
        self.capabilities = robot_capabilities(self)
        self._command_lock = Lock()
        self._stack = None
        self.device_lock = RLock()
        self.rest_owner = None
        self._saved_light = None
        self._peripherals = ExitStack()
        self.preview = None

    def release_rest(self, owner):
        """Loss of the controller must never turn sensors back on."""
        with self.device_lock:
            if self.rest_owner is owner:
                self.rest_owner = _UNCLAIMED

    def adopt_rest(self, owner):
        with self.device_lock:
            if self.rest_owner is _UNCLAIMED:
                self.rest_owner = owner
            return self.rest_owner is owner

    def _open_peripherals(self):
        with ExitStack() as opened:
            for name in ("camera", "microphone", "speaker"):
                if getattr(self, name) is not None:
                    opened.enter_context(self.open_device(name))
            self._peripherals = opened.pop_all()

    def set_rest(self, enabled, owner, *, lazy=False):
        """Serialize peripheral transitions with adapter access and preview reads."""
        with self.device_lock:
            if self.rest_owner is not None and self.rest_owner is not owner:
                raise RuntimeError("Robot is sleeping under another session")
            if enabled == (self.rest_owner is not None):
                return
            if enabled:
                self.rest_owner = owner
                if self.preview is not None:
                    self.preview.clear()
                if self.body is not None:
                    self.body.freeze(motion=True, light=True)
                    self._saved_light = self.body.state()["led"]
                    self.body.start("set_light", {"brightness": 0})
                self._peripherals.close()
            else:
                if not lazy:
                    self._open_peripherals()
                if self._saved_light is not None:
                    self.body.start("set_light", self._saved_light)
                    self._saved_light = None
                self.rest_owner = None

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
            if self.body is not None:
                stack.enter_context(self.open_device("body"))
            if self.rest_owner is None:
                self._open_peripherals()
            stack.callback(self._close_peripherals)
            self._stack = stack.pop_all()
        return self

    def _close_peripherals(self):
        self._peripherals.close()

    def __exit__(self, *exc):
        stack, self._stack = self._stack, None
        stack.close()

    def start(self, name, arguments=None):
        """Serialize starts across drivers so simultaneous dances cannot exchange soundtracks."""
        if name not in self.capabilities:
            raise ValueError(f"Unavailable robot capability: {name}")
        if arguments is not None and not isinstance(arguments, dict):
            raise ValueError(f"{name} arguments must be an object")
        with self._command_lock:
            return self.capabilities[name].start(self, {} if arguments is None else arguments)

    def execute(self, name, arguments=None):
        """Return the start receipt for playback or the result for immediate actions."""
        handle = self.start(name, arguments)
        return handle.receipt if hasattr(handle, "receipt") else handle.poll()["result"]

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
