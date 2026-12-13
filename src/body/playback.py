"""Prepare tracks under the lamp lock and give each run its own handle."""

from ..capabilities.base import Output
from ..utils.validation import number, validate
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


class PlaybackContext:
    """State at one scheduled start time. Only valid inside a capability's run()."""

    def __init__(self, lamp, capability, now):
        self._lamp = lamp
        self._capability = capability
        self._now = now
        self.pose = lamp.motion.sample(now)
        self.light = lamp.light.sample(now)
        self.joints = lamp.joints
        self.speeds = lamp.speeds
        self.calibration = lamp.calibration

    def play(self, *, motion=None, light=None, motion_phases=(), light_after_motion_beats=0,
             aim_target=None) -> Playback:
        """Validate every track before replacing any of the current playback."""
        lamp, now = self._lamp, self._now
        tracks = {}
        if motion is not None:
            if not motion:
                raise ValueError("Empty motion track")
            for duration, targets in motion:
                validate({"joints": targets, "duration_s": duration},
                         lamp.capabilities["move_joints"].parameters)
            # Repeated tracking frames must preserve the original arrival time.
            if aim_target is not None and lamp.aim_target == aim_target and now < lamp.motion.end:
                tracks[Output.MOTION] = lamp.motion
            else:
                tracks[Output.MOTION] = Timeline(self.pose, now, motion, self.speeds, phases=motion_phases)

        if light is not None:
            if not light:
                raise ValueError("Empty light track")
            for duration, targets in light:
                validate(duration, number(0, 60), "light beat duration")
                validate(targets, lamp.capabilities["set_light"].parameters)
            if light_after_motion_beats:
                # Use the actual arrival time after joint speed limits are applied.
                if motion is None or not 1 <= light_after_motion_beats <= len(motion):
                    raise ValueError("Light cue requires a matching motion beat")
                arrival = tracks[Output.MOTION].segments[light_after_motion_beats - 1].end
                light = [(arrival - now, {}), *light]
            tracks[Output.LIGHT] = Timeline(self.light, now, light)

        if not tracks or tracks.keys() != set(self._capability.outputs):
            raise ValueError("Playback tracks must match the declared outputs")

        name = self._capability.name
        end = max(track.end for track in tracks.values())
        receipt = {"action": name, "duration_s": end - now}
        if Output.MOTION in tracks:
            lamp.motion = tracks[Output.MOTION]
            lamp.motion_name = name if now < lamp.motion.end else None
            lamp.aim_target = aim_target
            if lamp.motion.phases:
                receipt["phases"] = lamp.motion.phases
        if Output.LIGHT in tracks:
            lamp.light = tracks[Output.LIGHT]
            lamp.light_name = name if now < lamp.light.end else None

        handle = Playback(lamp, receipt)
        for output, track in tracks.items():
            lamp._interrupt(output)
            if now < track.end:
                lamp._playing[output] = handle
        return handle
