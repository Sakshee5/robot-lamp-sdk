"""Compatibility constructor for camera-only deployments."""
from ...robot import Robot
from .robot import RobotAdapter


class CameraAdapter(RobotAdapter):
    def __init__(self, robot_id, *, resources, robot=None, source=None):
        if robot is None:
            robot = Robot(body=None, camera=source)
        super().__init__(robot_id, robot=robot, resources=resources, name="camera")
        if self.devices != ["camera"]:
            raise ValueError("Expected camera resources")
        self.camera = self.device = robot.camera
