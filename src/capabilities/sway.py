"""A repeatable motion-only cycle, independent of the idle shuffle."""

from ..sim.robot.lamp_model import offset_pose
from .base import BodyCapability
from .idle_shift import PATTERNS


class Sway(BodyCapability):
    name = "sway"
    description = "Sway gently from the current pose and settle back."

    def run(self, body, arguments):
        start = body.pose
        beats = [(seconds, offset_pose(start, delta)) for seconds, delta in PATTERNS["sway"]]
        return body.play(motion=[*beats, (.85, start)])
