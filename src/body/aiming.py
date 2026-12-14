"""Analytic pointing for Noodle's five-joint arm. Targets are meters in URDF base_link."""

from dataclasses import dataclass
from math import atan2, cos, degrees, hypot, isfinite, radians, sin, tan

from ..utils.validation import fields, number
from ..sim.robot.lamp_model import ARM


BASE_POINT = fields({axis: {"type": "number"} for axis in ("x", "y", "z")}, required=("x", "y", "z"))
IMAGE_POINT = fields({"x": number(0, 1), "y": number(0, 1), "aspect": {"type": "number", "exclusiveMinimum": 0}},
                     required=("x", "y", "aspect"))


@dataclass(frozen=True)
class Calibration:
    """Project normalized camera coordinates onto a plane in the lamp base frame."""
    position: tuple = (-0.120, 0.0, ARM.upright_head_z - 0.090)
    distance_m: float = 0.60
    horizontal_fov_deg: float = 62.0

    def __post_init__(self):
        if (len(self.position) != 3 or not all(map(isfinite, self.position))
                or not isfinite(self.distance_m) or self.distance_m <= 0
                or not 0 < self.horizontal_fov_deg < 180):
            raise ValueError("Invalid camera calibration")

    def project(self, x, y, aspect):
        if not (0 <= x <= 1 and 0 <= y <= 1 and isfinite(aspect) and aspect > 0):
            raise ValueError("Expected normalized image coordinates and positive aspect")
        px, py, pz = self.position
        half = self.distance_m * tan(radians(self.horizontal_fov_deg / 2))
        point = {"x": px - self.distance_m, "y": py + (2*x - 1)*half,
                 "z": pz + (1 - 2*y)*half/aspect}
        if not all(map(isfinite, point.values())):
            raise ValueError("Camera projection produced a non-finite target")
        return point


def camera_point(robot, arguments, name):
    """Validate a normalized point against the active camera before motion starts."""
    if robot.camera is None or robot.body.calibration is None:
        raise ValueError(f"{name} requires a camera and calibration for image targets")
    _, frame = robot.camera.latest_frame()
    height, width = frame.shape[:2]
    if height <= 0 or width <= 0 or arguments["aspect"] <= 0 or abs(arguments["aspect"] * height - width) > 1:
        raise ValueError(f"{name}: target aspect does not match the active camera frame")
    return dict(arguments, aspect=width / height)


def aiming_pose(target, joints):
    """Choose a coordinated arm posture, then aim the emitter through the world point."""
    x, y = target["x"], target["y"]
    z = target["z"] - ARM.upright_head_z
    azimuth = degrees(atan2(-y, -x))
    elevation = degrees(atan2(z, hypot(x, y)))

    def bounded(name, angle):
        return max(joints[name].minimum, min(joints[name].maximum, angle))

    # Many postures can illuminate a point. Use one continuous family: the base
    # carries most of the pan; the bent elbow opens as the target rises.
    base = bounded("base.yaw", 0.65 * azimuth)
    shoulder = bounded("shoulder.pitch", 20 + 0.28 * elevation)
    elbow = bounded("elbow.pitch", -34 + 0.55 * elevation)

    # Undo base yaw, then subtract the moving pitch pivot in that frame.
    pan, lower, upper = map(radians, (base, shoulder, shoulder + elbow))
    dx = x * cos(pan) + y * sin(pan) - ARM.lower * sin(lower) - ARM.upper * sin(upper)
    dy = -x * sin(pan) + y * cos(pan)
    dz = z + ARM.lower * (1 - cos(lower)) + ARM.upper * (1 - cos(upper))

    # Undo the arm's pitch. The shade faces local -X at zero neck yaw/head pitch.
    local_x = cos(upper) * dx - sin(upper) * dz
    local_z = sin(upper) * dx + cos(upper) * dz
    neck = degrees(atan2(-dy, -local_x))
    head = -degrees(atan2(local_z, hypot(local_x, dy)))
    pose = {"base.yaw": base, "shoulder.pitch": shoulder, "elbow.pitch": elbow,
            "neck.yaw": bounded("neck.yaw", neck), "head.pitch": bounded("head.pitch", head)}
    # A target between the head pivot and the emitting surface lies behind the beam.
    limited = (pose["neck.yaw"] != neck or pose["head.pitch"] != head
               or hypot(dx, dy, dz) < ARM.emitter_offset)
    return pose, limited


def require_aiming_pose(target, joints):
    """Only commit a pointing command if the forward beam can hit the target."""
    pose, limited = aiming_pose(target, joints)
    if limited:
        stops = [name for name in ("neck.yaw", "head.pitch")
                 if pose[name] in (joints[name].minimum, joints[name].maximum)]
        reason = f"joint limit on {', '.join(stops)}" if stops else "target behind the emitter"
        raise ValueError(f"Unreachable target {target} ({reason})")
    return pose
