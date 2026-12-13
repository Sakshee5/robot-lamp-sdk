from .base import Capability, Output


class Curious(Capability):
    name = "curious"
    description = "Glance sideways, pause and lean in for a closer look."
    outputs = (Output.MOTION,)

    def run(self, body, arguments):
        # The eyes find something first. The body follows for a closer inspection.
        motion = [
            (0.48, {"neck.yaw": 27}),
            (0.32, {"neck.yaw": 27}),
            (0.85, {"base.yaw": 22, "neck.yaw": 5, "shoulder.pitch": 4,
                    "elbow.pitch": -69, "head.pitch": -27}),
            (0.52, {"head.pitch": -8}),
            (0.48, {"head.pitch": -8}),
            (0.95, body.pose),
        ]
        return body.play(motion=motion)
