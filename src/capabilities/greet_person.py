from ..body.aiming import BASE_POINT, require_aiming_pose
from ..sim.robot.lamp_model import NEUTRAL_POSE_DEG
from ..utils.validation import fields
from .base import Capability, Output


class GreetPerson(Capability):
    name = "greet_person"
    description = "Turn toward the supplied lamp-base point, blink, then return to rest."
    parameters = fields({"target": BASE_POINT}, required=("target",))
    outputs = (Output.MOTION, Output.LIGHT)

    def run(self, body, arguments):
        pose = require_aiming_pose(arguments["target"], body.joints)
        motion = [(0.85, pose), (0.35, pose), (0.75, pose), (0.85, NEUTRAL_POSE_DEG)]
        light = [(0.07, {"brightness": 0}), (0.16, {"brightness": 0}), (0.10, body.light)]
        return body.play(motion=motion, light=light, light_after_motion_beats=2)
