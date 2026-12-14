"""Compatibility constructor for a single microphone or speaker."""
from ...robot import Robot
from ..resources import RESOURCES
from .robot import RobotAdapter


class AudioAdapter(RobotAdapter):
    def __init__(self, robot_id, name, device=None, *, robot=None):
        spec = RESOURCES.get(name)
        if spec is None or spec.device not in ("microphone", "speaker"):
            raise ValueError("Unknown audio resource")
        if robot is None:
            robot = Robot(body=None, **{spec.device: device})
        super().__init__(robot_id, robot=robot, resources=[name], name=name)
        self.device = getattr(robot, spec.device)
