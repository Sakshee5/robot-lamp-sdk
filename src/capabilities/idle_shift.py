"""Resting movements scored relative to the pose the foreground action left."""

from random import choice, uniform

from ..body.timeline import Timeline
from ..utils.validation import fields, number
from ..sim.robot.lamp_model import offset_pose
from .base import BodyCapability


# Each beat gives travel time in seconds and joint offsets in degrees.
# Unspecified joints hold their preceding target. An empty beat lets the gaze linger.
PATTERNS = {
    "look_around": (
        (0.45, {"neck.yaw": 28, "head.pitch": -7}),
        (0.72, {"base.yaw": 31, "neck.yaw": 9, "shoulder.pitch": -6}),
        (0.60, {}),
        (0.80, {"neck.yaw": -24, "head.pitch": 6}),
        (0.90, {"base.yaw": -16, "neck.yaw": -10, "shoulder.pitch": 3}),
        (0.32, {}),
    ),
    "sway": (
        (0.95, {"base.yaw": 18, "shoulder.pitch": 11, "elbow.pitch": -9, "neck.yaw": -6}),
        (1.55, {"base.yaw": -22, "shoulder.pitch": -9, "elbow.pitch": 12, "neck.yaw": 7}),
        (1.15, {"base.yaw": 9, "shoulder.pitch": 5, "elbow.pitch": -5, "neck.yaw": -3}),
    ),
    "fidget": (
        (0.52, {"base.yaw": 9, "shoulder.pitch": 8, "head.pitch": 10}),
        (0.24, {"neck.yaw": 10, "head.pitch": 4}),
        (0.31, {"neck.yaw": -8, "head.pitch": 12}),
        (0.23, {"neck.yaw": 5, "head.pitch": 6}),
        (0.18, {"neck.yaw": -3, "head.pitch": 9}),
        (0.32, {}),
    ),
    "stretch": (
        (0.65, {"shoulder.pitch": 8, "elbow.pitch": -13, "head.pitch": 8}),
        (1.20, {"shoulder.pitch": -17, "elbow.pitch": 23, "head.pitch": -16}),
        (0.58, {"base.yaw": -12, "neck.yaw": -14}),
        (0.48, {}),
    ),
}


class IdleShift(BodyCapability):
    name = "idle_shift"
    parameters = fields({"duration_s": number(1, 30)})
    description = "Make a small spontaneous glance, sway, fidget or stretch and settle back."

    def __init__(self):
        # Each lamp plays every pattern once per round.
        self.remaining = []
        self.previous = None

    def run(self, body, arguments):
        if "duration_s" in arguments:
            return self.play_window(body, arguments["duration_s"])
        return body.play(motion=self._shift(body.pose))

    def _shift(self, start):
        if not self.remaining:
            self.remaining.extend(PATTERNS)
        pattern = choice([name for name in self.remaining if name != self.previous])
        self.remaining.remove(pattern)
        self.previous = pattern

        direction = choice((-1, 1))
        amplitude = uniform(0.85, 1.15)
        tempo = uniform(0.85, 1.15)
        beats = []
        target = start
        for seconds, offsets in PATTERNS[pattern]:
            if offsets:
                delta = {joint: angle * amplitude * (direction if joint.endswith(".yaw") else 1)
                         for joint, angle in offsets.items()}
                target = offset_pose(start, delta)
            beats.append((seconds * tempo, target))
        beats.extend([(uniform(0.65, 1.0), start), (uniform(0.15, 0.65), start)])
        return beats

    def play_window(self, body, seconds):
        """Fit whole shifts and a final settling movement inside one activity window."""
        start = body.pose
        remaining = seconds
        beats = []
        while remaining >= 0.5:
            shift = Timeline(start, 0, self._shift(start), body.speeds)
            if shift.end > remaining:
                # A shorter last glance can still ease to a stop at the starting pose.
                first = shift.segments[0]
                half = remaining / 2
                scale = min(1, half / first.end)
                glance = {joint: angle + (first.target[joint] - angle) * scale for joint, angle in start.items()}
                beats.extend([(half, glance), (half, start)])
                remaining = 0
                break
            beats.extend((s.end - s.start, s.target) for s in shift.segments)
            remaining -= shift.end
        if remaining > 0:
            beats.append((remaining, start))
        return body.play(motion=beats)
