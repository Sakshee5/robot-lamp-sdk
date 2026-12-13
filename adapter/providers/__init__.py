"""Expose one robot, including cross-component operations, in a single manifest."""
from contextlib import ExitStack, contextmanager
from threading import Lock

import numpy as np

from ...camera import RealSense
from ...robot import Robot
from ...utils.validation import validate
from ..capabilities import ROBOT_OPERATIONS, operations_for
from ..resources import RESOURCES, Stream


class Session:
    def __init__(self, provider):
        self.provider = provider
        self.closed = False
        self.stack = None
        self._opened = set()
        self._lock = Lock()

    def _require(self, claims):
        # The service already owns the robot. In-process callers open only
        # devices used by the streams or commands they actually request.
        if self.stack is None:
            return
        with self._lock:
            for key in claims:
                device = RESOURCES[key].device
                if device not in self._opened:
                    self.stack.enter_context(self.provider.robot.open_device(device))
                    self._opened.add(device)

    def latest(self, stream):
        if self.closed or stream not in self.provider.readers:
            raise ValueError("Inactive or unknown stream")
        self._require(self.provider.streams[stream]["claims"])
        return self.provider.readers[stream]()

    def start(self, name, arguments):
        if self.closed or name not in self.provider.operations or not isinstance(arguments, dict):
            raise ValueError("Inactive or unknown operation")
        self._require(self.provider.operations[name]["claims"])
        return self.provider.start(name, arguments)


class RobotAdapter:
    def __init__(self, robot_id, *, robot=None, resources=None, capabilities=None, name="robot"):
        self.robot_id = robot_id
        self.robot = robot if robot is not None else Robot()
        self.name = name
        self._open = False
        self.streams = {}
        self.readers = {}
        self.resources = []
        self.devices = []
        for key in RESOURCES if resources is None else resources:
            if key not in RESOURCES or key in self.resources:
                raise ValueError(f"Unknown or duplicate resource {key}")
            spec = RESOURCES[key]
            device = getattr(self.robot, spec.device)
            if device is None or not self._supports(device, key, spec):
                if resources is None:
                    continue
                raise ValueError(f"Selected robot cannot provide {key}")
            self.resources.append(key)
            if spec.device not in self.devices:
                self.devices.append(spec.device)
            if isinstance(spec, Stream):
                self.readers[key] = getattr(device, spec.method)
                info = {"output": spec.schema, "claims": {key: spec.access}}
                if key == "lamp.state":
                    info["role"] = "state"
                elif key == "audio.input":
                    info["sample_rate"] = device.sample_rate
                self.streams[key] = info
        if not self.resources:
            raise ValueError("No supported robot resources")
        self.operations = operations_for(self.robot, capabilities, self.resources)

    @staticmethod
    def _supports(device, key, spec):
        if isinstance(device, RealSense):
            if key == "camera.rgbd" and not device.rgbd:
                return False
            if key == "camera.pointcloud" and not device.pointcloud:
                return False
        if isinstance(spec, Stream):
            return callable(getattr(device, spec.method, None))
        if key == "audio.output":
            return callable(getattr(device, "play", None))
        return True

    def describe(self):
        return {"version": 1, "robot_id": self.robot_id, "provider": self.name,
                "resources": self.resources, "streams": self.streams, "operations": self.operations}

    def start(self, name, arguments):
        info = self.operations[name]
        if name == "audio.output":
            samples = arguments.get("samples")
            if isinstance(samples, np.ndarray) and samples.dtype != np.float32:
                raise ValueError("Expected mono float32 audio")
        elif name == "aim_light_at":
            validate(arguments, info["parameters"], f"{name} arguments")
        return self.robot.start(ROBOT_OPERATIONS[name].native or name, arguments)

    @contextmanager
    def bind(self):
        """Expose an already-open robot without reopening any hardware."""
        if self._open:
            raise RuntimeError(f"{self.name} already open")
        self._open = True
        session = Session(self)
        try:
            yield session
        finally:
            session.closed = True
            self._open = False

    @contextmanager
    def open(self):
        with self.bind() as session, ExitStack() as stack:
            session.stack = stack
            yield session
