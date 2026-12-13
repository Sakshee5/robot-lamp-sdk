from ..sim.robot.lamp_model import NEUTRAL_POSE_DEG
from .base import Capability, Output


class Spin(Capability):
    name = "spin"
    description = "Move to neutral, sweep the base left and right, then return to neutral."
    outputs = (Output.MOTION,)

    def run(self, body, arguments):
        motion = [(0, NEUTRAL_POSE_DEG), (1.2, {"base.yaw": -100}), (2.5, {"base.yaw": 100}),
                  (1.2, {"base.yaw": NEUTRAL_POSE_DEG["base.yaw"]})]
        return body.play(motion=motion, motion_phases=((0, "neutral"), (1, "sweep")))
