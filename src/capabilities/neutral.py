from ..sim.robot.lamp_model import NEUTRAL_POSE_DEG
from .base import Capability, Output


class Neutral(Capability):
    name = "neutral"
    description = "Return to the resting pose and hold it."
    outputs = (Output.MOTION,)

    def run(self, body, arguments):
        # The joint speed limits determine the return time, including zero at rest.
        return body.play(motion=[(0, NEUTRAL_POSE_DEG)])
