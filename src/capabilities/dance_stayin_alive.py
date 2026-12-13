from ._dance import ICE, MINT, VIOLET, Cue, light_steps, motion_steps
from .base import Capability, Output


CUES = (
    # Coil both yaw axes, then drive them together while the shade climbs.
    Cue(0.22,   -8,   5,  -6,  -9,   7),
    Cue(0.80,  -34,  -9,  10, -37, -17),
    Cue(1.38,  -60,   8, -12, -64,  12, hold=0.12),
    Cue(1.95,  -36,  -5,   5, -40, -10),
    Cue(2.53,   -5,  12, -15,  -8,  15),
    Cue(3.69,   58, -17,  18,  55, -24),
    Cue(4.28,   86,   3,  20,  72, -26, hold=0.10),
    # Cut down across the floor, lock, then throw one last high point.
    Cue(4.86,   61, -10,   2,  48,  -2),
    Cue(5.44,   31,   5, -20,  17,  24, hold=0.11),
    Cue(6.02,    7,  -9,   0,  -7,   0),
    Cue(6.59,  -20,   8,  18, -24, -25, hold=0.10),
    Cue(7.17),
)
ACCENTS = (
    (0.22, MINT), (0.80, VIOLET), (1.38, ICE), (1.95, MINT), (2.53, VIOLET),
    (3.12, MINT), (3.69, VIOLET), (4.28, ICE), (4.86, MINT), (5.44, VIOLET),
    (6.02, MINT), (6.59, ICE)
)


class DanceStayinAlive(Capability):
    name = "dance_stayin_alive"
    description = "Dance to Stayin' Alive with disco turns, pointing poses and colored light."
    outputs = (Output.MOTION, Output.LIGHT)

    def run(self, body, arguments):
        return body.play(motion=motion_steps(body.pose, CUES),
                         light=light_steps(body.light, ACCENTS, dim=0.32, end=CUES[-1].at))
