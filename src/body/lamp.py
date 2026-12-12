import threading
import time

from robot_lamp_sdk.action_schema import number, validate
from .aiming import Calibration, require_aiming_pose
from ..capabilities.catalog import build_catalog
from ..capabilities.compositions import greeting
from ..capabilities.definitions import Composition, Output
from ..capabilities.idle import idle_gesture, idle_window
from ..capabilities.primitives import DEFAULT_JOINT_DURATION_S, build_primitives
from ..sim.robot.lamp_model import NEUTRAL_POSE_DEG, load_joints
from .timeline import Timeline


class Playback:
    """A handle can only freeze tracks that still belong to this action."""

    def __init__(self, lamp, receipt):
        self.lamp = lamp
        self.receipt = receipt
        self.interrupted = False

    def poll(self):
        with self.lamp.lock:
            self.lamp._expire(self.lamp.clock())
            if self in self.lamp._playing.values():
                status = "running"
            else:
                status = "cancelled" if self.interrupted else "completed"
            return {"status": status, "result": self.receipt}

    def cancel(self):
        with self.lamp.lock:
            now = self.lamp.clock()
            self.lamp._expire(now)
            self.lamp._freeze(now, self.lamp._playing.get(Output.MOTION) is self,
                              self.lamp._playing.get(Output.LIGHT) is self)


class Lamp:
    """Owns motion and light independently of HTTP, the viewer, or a voice client."""

    def __init__(self, clock=time.monotonic, *, calibration=Calibration()):
        self.clock = clock
        self.calibration = calibration
        self._playing = {}
        self.lock = threading.Lock()
        self.joints = load_joints()
        self.speeds = {name: joint.speed for name, joint in self.joints.items()}
        primitives = build_primitives(
            self.joints, move_joints=self._move_joints, set_light=self._set_light,
            aim_light_at=self._aim_light_at, stop=self._stop)
        self._idle_shift = idle_gesture()
        self.capabilities = build_catalog(primitives, self._idle_shift, self._play, self._greet_person)
        now = clock()
        self.motion = Timeline(NEUTRAL_POSE_DEG, now)
        self.light = Timeline({"brightness": 0.7, "color": "#ffdc9e"}, now)
        self.motion_name = self.light_name = None
        self.aim_target = None

    def state(self):
        with self.lock:
            now = self.clock()
            joints = self.motion.sample(now)
            motion = self.motion_name if now < self.motion.end else None
            return {"joints_deg": joints,
                    "is_neutral": motion is None and joints == NEUTRAL_POSE_DEG,
                    "led": self.light.sample(now),
                    "aim_target": self.aim_target.copy() if self.aim_target else None,
                    "motion": motion,
                    "light_effect": self.light_name if now < self.light.end else None}

    def _expire(self, now):
        if now >= self.motion.end:
            self._playing.pop(Output.MOTION, None)
        if now >= self.light.end:
            self._playing.pop(Output.LIGHT, None)

    def _interrupt(self, output):
        previous = self._playing.pop(output, None)
        if previous is not None:
            previous.interrupted = True

    def _freeze(self, now, motion, light):
        if motion:
            self._interrupt(Output.MOTION)
            self.aim_target = None
            self.motion = Timeline(self.motion.sample(now), now)
            self.motion_name = None
        if light:
            self._interrupt(Output.LIGHT)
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
        score = self._idle_shift.tracks[Output.MOTION]
        with self.lock:
            timeline = idle_window(self.motion.sample(start_at), start_at, seconds, self.speeds, score)
            self._expire(start_at)
            self._interrupt(Output.MOTION)
            self.motion = timeline
            self.aim_target = None
            self.motion_name = "idle_shift"
            return self.motion.end - start_at

    def _stop(self, arguments, now):
        self._freeze(now, motion=True, light=True)
        return now

    def _move_joints(self, arguments, now):
        beats = [(arguments.get("duration_s", DEFAULT_JOINT_DURATION_S), arguments["joints"])]
        self.motion = Timeline(self.motion.sample(now), now, beats, self.speeds)
        self.motion_name = "move_joints"
        return self.motion.end

    def _aim_light_at(self, target, now):
        image_point = "aspect" in target
        if image_point:
            if self.calibration is None:
                raise ValueError("Image aiming requires camera calibration")
            target = self.calibration.project(**target)
        current = self.motion.sample(now)
        if "right_deg" in target:
            # The mounted shade pans right with negative neck yaw and tilts down with positive pitch.
            pose = {**current, "neck.yaw": current["neck.yaw"] - target["right_deg"],
                    "head.pitch": current["head.pitch"] + target["down_deg"]}
            validate({"joints": pose}, self.capabilities["move_joints"].parameters, "relative aim")
            point = None
        else:
            pose = require_aiming_pose(target, self.joints)
            point = {**target, "limited": False}
            # Repeated frames must not restart the easing curve on every update.
            if self.aim_target == point and now < self.motion.end:
                return self.motion.end
        # Small tracking corrections need only the speed-limited travel time.
        duration = 0 if image_point or pose == current else DEFAULT_JOINT_DURATION_S
        end = self._move_joints({"joints": pose, "duration_s": duration}, now)
        self.motion_name = "aim_light_at"
        self.aim_target = point
        return end

    def _greet_person(self, arguments, now):
        pose = require_aiming_pose(arguments["target"], self.joints)
        return self._play(greeting(pose), arguments, now)

    def _set_light(self, arguments, now):
        self.light = Timeline({**self.light.sample(now), **arguments}, now)
        self.light_name = None
        return now

    def _play(self, composition: Composition, arguments: dict, now: float) -> float:
        # Prepare every track before committing any of them to the live body.
        tracks = {}
        # Prepare motion first so light cues can use actual joint arrival times.
        for output in sorted(composition.tracks, key=lambda track: track == Output.LIGHT):
            score = composition.tracks[output]
            start = (self.motion if output == Output.MOTION else self.light).sample(now)
            beats = score(start)
            if not beats:
                raise ValueError(f"Empty {output.value} track")
            if output == Output.MOTION:
                for duration, targets in beats:
                    validate({"joints": targets, "duration_s": duration},
                             self.capabilities["move_joints"].parameters)
                tracks[output] = Timeline(start, now, beats, self.speeds, phases=composition.motion_phases)
            elif output == Output.LIGHT:
                for duration, targets in beats:
                    validate(duration, number(0, 60), "light beat duration")
                    validate(targets, self.capabilities["set_light"].parameters)
                if composition.light_after_motion_beats:
                    arrival = tracks[Output.MOTION].segments[composition.light_after_motion_beats - 1].end
                    beats = [(arrival - now, {}), *beats]
                tracks[output] = Timeline(start, now, beats)
            else:
                raise ValueError(f"Unsupported output: {output}")

        if Output.MOTION in tracks:
            self.motion, self.motion_name = tracks[Output.MOTION], composition.name
        if Output.LIGHT in tracks:
            self.light, self.light_name = tracks[Output.LIGHT], composition.name
        return max(track.end for track in tracks.values())

    def execute(self, action, arguments, *, start_at=None):
        return self.start(action, arguments, start_at=start_at).receipt

    def start(self, action, arguments, *, start_at=None):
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
                end = capability.execute(arguments, now)
            except ValueError as exc:
                raise ValueError(f"{action}: {exc}") from exc
            if Output.MOTION in capability.outputs and action != "aim_light_at":
                self.aim_target = None
            result = {"action": action, "duration_s": end - now}
            if action == "aim_light_at":
                result["already_at_target"] = end == now
            if Output.MOTION in capability.outputs and self.motion.phases:
                result["phases"] = self.motion.phases
            handle = Playback(self, result)
            for output in capability.outputs:
                self._interrupt(output)
                self._playing[output] = handle
            self._expire(now)
            return handle
