"""Expose one robot, including cross-component operations, in a single manifest."""
from contextlib import ExitStack, contextmanager
from threading import Lock

import numpy as np

from ...body.aiming import camera_point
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

    def adopt_rest(self):
        if self.closed:
            raise ValueError("Inactive session")
        return self.provider.robot.adopt_rest(self)

    def set_rest(self, enabled, *, owner=None):
        if self.closed or type(enabled) is not bool:
            raise ValueError("Inactive session or invalid rest mode")
        robot = self.provider.robot
        with robot.device_lock:
            robot.set_rest(enabled, owner or self, lazy=self.stack is not None)
            if enabled and self.stack is not None:
                self.stack.close()
                self._opened.clear()

    def latest(self, stream):
        if self.closed or stream not in self.provider.readers:
            raise ValueError("Inactive or unknown stream")
        with self.provider.robot.device_lock:
            if self.provider.robot.rest_owner is not None and stream != "lamp.state":
                raise RuntimeError("Robot is sleeping")
            self._require(self.provider.streams[stream]["claims"])
            return self.provider.readers[stream]()

    def read_since(self, stream, cursor):
        if self.closed or stream not in self.provider.streams or not self.provider.streams[stream].get("ordered"):
            raise ValueError("Inactive or unordered stream")
        with self.provider.robot.device_lock:
            if self.provider.robot.rest_owner is not None:
                raise RuntimeError("Robot is sleeping")
            self._require(self.provider.streams[stream]["claims"])
            return self.provider.robot.microphone.read_since(cursor)

    def start(self, name, arguments, *, owner=None):
        if self.closed or name not in self.provider.operations or not isinstance(arguments, dict):
            raise ValueError("Inactive or unknown operation")
        with self.provider.robot.device_lock:
            sleeping = self.provider.robot.rest_owner
            if sleeping is not None and (sleeping is not (owner or self) or name not in ("droop", "neutral")):
                raise RuntimeError("Robot is sleeping")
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
                    if callable(getattr(device, "read_since", None)):
                        info["ordered"] = True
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
                "rest_control": {"droop", "neutral"} <= self.operations.keys(),
                "resources": self.resources, "streams": self.streams, "operations": self.operations}

    def start(self, name, arguments):
        info = self.operations[name]
        if name == "audio.output":
            samples = arguments.get("samples")
            if isinstance(samples, np.ndarray) and samples.dtype != np.float32:
                raise ValueError("Expected mono float32 audio")
        elif name in ("aim_light_at", "greet_image"):
            validate(arguments, info["parameters"], f"{name} arguments")
            if name == "greet_image":
                image = camera_point(self.robot, arguments, name)
                arguments = {"target": self.robot.body.calibration.project(**image)}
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
            self.robot.release_rest(session)
            session.closed = True
            self._open = False

    @contextmanager
    def open(self):
        with self.bind() as session, ExitStack() as stack:
            session.stack = stack
            yield session
