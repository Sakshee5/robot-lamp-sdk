"""Local v1 provider for a simulated lamp with a fixed, calibrated camera."""
from contextlib import contextmanager
from dataclasses import dataclass
from math import isfinite, radians, tan
from time import monotonic

from ...body.lamp import Lamp
from ...action_schema import validate
from ..capabilities import operations_for
from ..resources import BODY_RESOURCES
from ...body.lamp_model import ARM, LAMP_URDF, VIEW_POSITION, VIEW_TARGET, load_joints


@dataclass(frozen=True)
class Calibration:
    position: tuple = (-0.120, 0.0, ARM.upright_head_z - 0.090)
    distance_m: float = 0.60
    horizontal_fov_deg: float = 62.0

    def __post_init__(self):
        if (len(self.position) != 3 or not all(map(isfinite, self.position))
                or not isfinite(self.distance_m) or self.distance_m <= 0
                or not 0 < self.horizontal_fov_deg < 180):
            raise ValueError("Invalid camera calibration")

    def project(self, x, y, aspect):
        if not (0 <= x <= 1 and 0 <= y <= 1 and isfinite(aspect) and aspect > 0):
            raise ValueError("Expected normalized image coordinates and positive aspect")
        px, py, pz = self.position
        half = self.distance_m * tan(radians(self.horizontal_fov_deg / 2))
        return {"x": px - self.distance_m, "y": py + (2*x - 1)*half,
                "z": pz + (1 - 2*y)*half/aspect}


class Playback:
    def __init__(self, session, name, claims, receipt):
        self.session = session
        self.name = name
        self.claims = claims
        self.receipt = receipt
        self.status = "running"

    def poll(self):
        if self.status == "running" and not self.session.lamp.capabilities[self.name].active(
                self.session.lamp.state()):
            self.status = "completed"
            self.session.active.discard(self)
        return {"status": self.status, "result": self.receipt}

    def cancel(self):
        if self.poll()["status"] == "running":
            self.session.lamp.capabilities[self.name].freeze(self.session.lamp)
            self.session.active.discard(self)
            self.status = "cancelled"


class Session:
    def __init__(self, lamp, calibration, operations, streams):
        self.streams = streams
        self.lamp = lamp
        self.calibration = calibration
        self.operations = operations
        self.active = set()
        self.closed = False

    def latest(self, stream):
        if self.closed or stream not in self.streams:
            raise ValueError("Inactive or unknown stream")
        return self.lamp.clock(), self.lamp.state()

    def start(self, name, arguments):
        if self.closed or name not in self.operations:
            raise ValueError("Inactive or unknown operation")
        claims = self.operations[name]["claims"]
        for op in tuple(self.active):
            if op.poll()["status"] == "running" and claims.keys() & op.claims.keys():
                raise RuntimeError("Lamp output is busy")
        if name == "aim_light_at":
            validate(arguments, self.operations[name]["parameters"])
            arguments = self.calibration.project(**arguments)
        handle = Playback(self, name, claims, self.lamp.execute(name, arguments))
        self.active.add(handle)
        return handle


class LampAdapter:
    def __init__(self, robot_id, *, resources=BODY_RESOURCES, capabilities=None,
                 clock=monotonic, calibration=Calibration()):
        self.robot_id = robot_id
        self.lamp = Lamp(clock)
        self.calibration = calibration
        self.resources = list(resources)
        self.operations = operations_for(self.lamp, capabilities, self.resources, calibration)
        self._open = False

    def describe(self):
        streams = {}
        if "lamp.state" in self.resources:
            streams["lamp.state"] = {"output": "lamp-state.v1", "claims": {"lamp.state": "read"}}
        return {"version": 1, "robot_id": self.robot_id, "provider": "lamp",
                "resources": self.resources, "operations": self.operations, "streams": streams}

    @contextmanager
    def open(self):
        if self._open:
            raise RuntimeError("Lamp already open")
        session = Session(self.lamp, self.calibration, self.operations, self.describe()["streams"])
        self._open = True
        try:
            yield session
        finally:
            session.closed = True
            self._open = False
            for operation in tuple(session.active):
                operation.cancel()


def viewer_model():
    return {"url": "/robot/" + LAMP_URDF.name,
            "view": {"position": VIEW_POSITION, "target": VIEW_TARGET},
            "joints": {name: joint.urdf_name for name, joint in load_joints().items()}}
