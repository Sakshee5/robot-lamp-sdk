"""Beat-locked poses and LED accents for the local dance excerpts."""

from dataclasses import dataclass

from ..sim.robot.lamp_model import offset_pose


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
