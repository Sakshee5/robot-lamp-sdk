from ..utils.validation import fields, number
from .base import Capability, Output


DEFAULT_JOINT_DURATION_S = 0.5


class MoveJoints(Capability):
    name = "move_joints"
    description = "Move selected joints to absolute angles in degrees."
    outputs = (Output.MOTION,)

    def __init__(self, joints):
        targets = fields({name: {**number(joint.minimum, joint.maximum),
                                 "title": name.replace(".", " ").capitalize() + " (degrees)"}
                          for name, joint in joints.items()}, minimum=1)
        if joints:
            example = "base.yaw" if "base.yaw" in joints else next(iter(joints))
            joint = joints[example]
            targets["properties"][example]["examples"] = [max(joint.minimum, min(10, joint.maximum))]
        self.parameters = fields({
            "joints": targets,
            "duration_s": {
                **number(0, 60), "title": "Duration (seconds)",
                "description": f"Defaults to {DEFAULT_JOINT_DURATION_S} seconds. Joint speed limits can extend the movement.",
            },
        }, required=["joints"])

    def run(self, body, arguments):
        duration = arguments.get("duration_s", DEFAULT_JOINT_DURATION_S)
        return body.play(motion=[(duration, arguments["joints"])])
