"""Translate the native lamp catalog into controller operations."""
from time import monotonic

from ...utils.validation import validate
from ...body.aiming import Calibration, IMAGE_POINT
from ...robot import Robot
from ..capabilities import operations_for
from ..resources import BODY_RESOURCES, RESOURCES
from . import Provider


class LampAdapter(Provider):
    def __init__(self, robot_id, *, robot=None, resources=BODY_RESOURCES, capabilities=None,
                 clock=monotonic, calibration=Calibration()):
        if robot is None:
            robot = Robot(clock=clock, calibration=calibration)
        super().__init__(robot_id, robot, "body", "lamp")
        self.lamp = self.device
        self.resources = list(resources)
        self.operations = operations_for(self.lamp, capabilities, self.resources)
        if "lamp.state" in self.resources:
            self.streams["lamp.state"] = {"output": RESOURCES["lamp.state"].schema,
                                          "claims": {"lamp.state": "read"}}
            self.readers["lamp.state"] = lambda: (self.lamp.clock(), self.robot.state())

    def start(self, name, arguments):
        if name == "aim_light_at":
            validate(arguments, IMAGE_POINT, f"{name} arguments")
        return self.robot.start(name, arguments)
