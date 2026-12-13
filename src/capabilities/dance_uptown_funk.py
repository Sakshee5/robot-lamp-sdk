from ._dance import GOLD, ICE, PINK, Cue, light_steps, motion_steps
from .base import Capability, Output


CUES = (
    #    sec   base shoulder elbow neck head
    # Cock left and hang there through the vocal.
    Cue(0.34,  -16,   8, -10, -14,  10, hold=0.13),
    Cue(1.00,  -42,  -8,   8, -38, -12, hold=0.43),
    Cue(1.73,  -42,   1,  -4, -52,   2, hold=0.15),
    # Ratchet around in the same direction. The arm pistons on every horn stab.
    Cue(2.12,  -32,   9, -14, -42,  14, hold=0.12),
    Cue(2.64,  -11,  -3,   2, -20,  -7, hold=0.08),
    Cue(3.16,   12,   8, -13,   4,  12, hold=0.09),
    Cue(3.69,   35,  -5,   4,  29,  -9, hold=0.09),
    Cue(4.21,   58,   7, -12,  52,  10, hold=0.11),
    Cue(4.73,   76,  -5,   4,  67, -10, hold=0.07),
    # Rewind in three punches.
    Cue(5.25,   52,   8, -13,  42,  11, hold=0.06),
    Cue(5.78,   27,  -6,   4,  15, -12, hold=0.04),
    Cue(6.30),
)
ACCENTS = (
    (0.04, GOLD), (0.34, PINK), (1.73, PINK), (2.12, ICE), (2.64, GOLD),
    (3.16, PINK), (3.69, GOLD), (4.21, PINK), (4.73, ICE), (5.25, GOLD),
    (5.78, PINK)
)


class DanceUptownFunk(Capability):
    name = "dance_uptown_funk"
    description = "Dance to Uptown Funk with sharp turns and pink, gold and blue light."
    outputs = (Output.MOTION, Output.LIGHT)

    def run(self, body, arguments):
        return body.play(motion=motion_steps(body.pose, CUES),
                         light=light_steps(body.light, ACCENTS, dim=0.16, end=CUES[-1].at))
