"""Compatibility constructor for applications exposing only the lamp driver."""
from time import monotonic

from ...body.aiming import Calibration
from ...robot import Robot
from ..resources import BODY_RESOURCES
from .robot import RobotAdapter


class LampAdapter(RobotAdapter):
    def __init__(self, robot_id, *, robot=None, resources=BODY_RESOURCES, capabilities=None,
                 clock=monotonic, calibration=Calibration()):
        if robot is None:
            robot = Robot(clock=clock, calibration=calibration)
        super().__init__(robot_id, robot=robot, resources=resources, capabilities=capabilities, name="lamp")
        self.lamp = self.device = robot.body
