from .base import Capability, Output


class Excited(Capability):
    name = "excited"
    description = "Tuck down, spring up and perk the shade in delight."
    outputs = (Output.MOTION,)

    def run(self, body, arguments):
        tuck = {"shoulder.pitch": 32, "elbow.pitch": -69, "head.pitch": 4}
        perk = {"shoulder.pitch": 17, "elbow.pitch": -45, "head.pitch": -23}
        motion = [
            (0.42, tuck),
            (0.55, {**perk, "neck.yaw": -15}),
            (0.55, tuck),
            (0.55, {**perk, "neck.yaw": 15}),
            (0.28, {"head.pitch": -31}),
            (0.7, body.pose),
        ]
        return body.play(motion=motion)
