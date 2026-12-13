"""Beat-locked poses and LED accents for the local dance excerpts."""

from dataclasses import dataclass

from ..sim.robot.lamp_model import offset_pose
from ..audio.music import soundtrack
from ..utils.validation import validate
from .base import BodyCapability


class DancePlayback:
    """Each child handle cancels only the tracks this dance still owns."""

    def __init__(self, body, audio, seconds):
        self.body, self.audio = body, audio
        self.receipt = dict(body.receipt, duration_s=max(body.receipt["duration_s"], seconds))

    def poll(self):
        try:
            statuses = {self.body.poll()["status"], self.audio.poll()["status"]}
        except Exception:
            self.cancel()
            raise
        if "running" in statuses:
            status = "running"
        else:
            status = "cancelled" if "cancelled" in statuses else "completed"
        return {"status": status, "result": self.receipt}

    def cancel(self):
        try:
            self.audio.cancel()
        finally:
            self.body.cancel()


class Dance(BodyCapability):
    recording: str

    def start(self, robot, arguments):
        validate(arguments, self.parameters, self.name)
        rate = robot.speaker.sample_rate
        samples = soundtrack(self.recording, rate)
        # Open the audio stream first so device startup time never eats into the choreography.
        audio = robot.speaker.play(samples)
        try:
            body = super().start(robot, arguments)
        except BaseException:
            audio.cancel()
            raise
        return DancePlayback(body, audio, len(samples) / rate)


@dataclass(frozen=True)
class Cue:
    at: float  # Arrival time in the recording.
    base: float = 0
    shoulder: float = 0
    elbow: float = 0
    neck: float = 0
    head: float = 0
    hold: float = 0  # Seconds to lock this pose before moving again.

    def pose(self, start):
        return offset_pose(start, {"base.yaw": self.base, "shoulder.pitch": self.shoulder,
                                   "elbow.pitch": self.elbow, "neck.yaw": self.neck,
                                   "head.pitch": self.head})


def motion_steps(start, cues):
    steps = []
    previous = 0
    for cue in cues:
        pose = cue.pose(start)
        steps.append((cue.at - previous, pose))
        if cue.hold:
            steps.append((cue.hold, pose))
        previous = cue.at + cue.hold
    return steps


def light_steps(start, accents, dim, end):
    steps = []
    previous = 0
    for hit, color in accents:
        # Cut to the new gel just before the hit, peak on the drum, then decay.
        steps.extend([(hit - 0.03 - previous, {"brightness": dim}),
                      (0, {"color": color}), (0.03, {"brightness": 1}),
                      (0.08, {"brightness": 1}), (0.15, {"brightness": dim})])
        previous = hit + 0.23
    steps.append((end - previous, start))
    return steps


PINK = "#ff2381"
GOLD = "#ffae12"
ICE = "#a9faff"
VIOLET = "#a65bff"
MINT = "#1effb4"
