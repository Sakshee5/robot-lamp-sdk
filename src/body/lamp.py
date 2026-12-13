"""Lamp state, output ownership and capability dispatch."""

import threading
import time

from ..capabilities.registry import build_registry
from ..sim.robot.lamp_model import NEUTRAL_POSE_DEG, load_joints
from ..utils.validation import number, validate
from .aiming import Calibration
from .playback import Playback, PlaybackContext, Track
from .timeline import Timeline


class Lamp:
    """Owns motion and light independently of HTTP, the viewer, or a voice client."""

    def __init__(self, clock=time.monotonic, *, calibration=Calibration()):
        self.clock = clock
        self.calibration = calibration
        self._playing = {}
        self.lock = threading.Lock()
        self.joints = load_joints()
        self.speeds = {name: joint.speed for name, joint in self.joints.items()}
        self.capabilities = build_registry(self.joints)
        now = clock()
        self.motion = Timeline(NEUTRAL_POSE_DEG, now)
        self.light = Timeline({"brightness": 0.7, "color": "#ffdc9e"}, now)
        self.motion_name = self.light_name = None
        self.aim_target = None

    def state(self):
        return self.latest_state()[1]

    def latest_state(self):
        """Return the timestamp and lamp state sampled at that instant."""
        with self.lock:
            now = self.clock()
            joints = self.motion.sample(now)
            motion = self.motion_name if now < self.motion.end else None
            return now, {
                "joints_deg": joints,
                "is_neutral": motion is None and joints == NEUTRAL_POSE_DEG,
                "led": self.light.sample(now),
                "aim_target": self.aim_target.copy() if self.aim_target else None,
                "motion": motion,
                "light_effect": self.light_name if now < self.light.end else None,
            }

    def _expire(self, now):
        if now >= self.motion.end:
            self._playing.pop(Track.MOTION, None)
        if now >= self.light.end:
            self._playing.pop(Track.LIGHT, None)

    def _interrupt(self, output):
        previous = self._playing.pop(output, None)
        if previous is not None:
            previous.interrupted = True

    def _freeze(self, now, motion, light):
        if motion:
            self._interrupt(Track.MOTION)
            self.aim_target = None
            self.motion = Timeline(self.motion.sample(now), now)
            self.motion_name = None
        if light:
            self._interrupt(Track.LIGHT)
            self.light = Timeline(self.light.sample(now), now)
            self.light_name = None

    def freeze(self, *, motion, light):
        """Hold selected outputs at their current values."""
        with self.lock:
            now = self.clock()
            self._expire(now)
            self._freeze(now, motion, light)

    def play_idle_window(self, seconds, *, start_at):
        validate(seconds, number(1, 30), "idle movement duration")
        idle = self.capabilities["idle_shift"]
        with self.lock:
            self._expire(start_at)
            body = PlaybackContext(self, idle, start_at)
            return idle.play_window(body, seconds).receipt["duration_s"]

    def execute(self, action, arguments, *, start_at=None):
        return self.start(action, arguments, start_at=start_at).receipt

    def start(self, action, arguments, *, start_at=None) -> Playback:
        """Anchor playback to the monotonic clock or a runtime step's scheduled start."""
        try:
            capability = self.capabilities[action]
        except KeyError:
            raise ValueError(f"Unknown lamp capability: {action}") from None
        validate(arguments, capability.parameters, f"{action} arguments")
        with self.lock:
            now = self.clock() if start_at is None else start_at
            self._expire(now)
            try:
                return capability.run(PlaybackContext(self, capability, now), arguments)
            except ValueError as exc:
                raise ValueError(f"{action}: {exc}") from exc
