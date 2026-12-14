from ..body.aiming import BASE_POINT, IMAGE_POINT, camera_point, require_aiming_pose
from ..utils.validation import fields, validate
from .base import BodyCapability
from .move_joints import DEFAULT_JOINT_DURATION_S


PAN_TILT = fields({axis: {"type": "number"} for axis in ("right_deg", "down_deg")},
                  required=("right_deg", "down_deg"))


class AimLightAt(BodyCapability):
    name = "aim_light_at"
    description = "Aim at a base-frame point, normalized image point, or relative pan and tilt."
    parameters = {"type": "object", "anyOf": [BASE_POINT, IMAGE_POINT, PAN_TILT]}

    def start(self, robot, arguments):
        if "aspect" in arguments:
            validate(arguments, IMAGE_POINT, self.name)
            arguments = camera_point(robot, arguments, self.name)
        return super().start(robot, arguments)

    def run(self, body, arguments):
        target = arguments
        image_point = "aspect" in target
        if image_point:
            if body.calibration is None:
                raise ValueError("Image aiming requires camera calibration")
            target = body.calibration.project(**target)

        if "right_deg" in target:
            # Right is negative neck yaw. Down is positive head pitch.
            pose = {**body.pose, "neck.yaw": body.pose["neck.yaw"] - target["right_deg"],
                    "head.pitch": body.pose["head.pitch"] + target["down_deg"]}
            point = None
        else:
            pose = require_aiming_pose(target, body.joints)
            point = {**target, "limited": False}

        # Tracking corrections need only the speed-limited travel time.
        duration = 0 if image_point or pose == body.pose else DEFAULT_JOINT_DURATION_S
        handle = body.play(motion=[(duration, pose)], aim_target=point)
        handle.receipt["already_at_target"] = handle.receipt["duration_s"] == 0
        return handle
