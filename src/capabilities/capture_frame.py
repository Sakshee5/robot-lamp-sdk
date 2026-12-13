from ..utils.validation import validate
from .base import RobotCapability


class CaptureFrame(RobotCapability):
    name = "capture_frame"
    description = "Encode the latest camera frame as a timestamped PNG."

    def start(self, robot, arguments):
        validate(arguments, self.parameters, self.name)
        return robot.capture_frame()
