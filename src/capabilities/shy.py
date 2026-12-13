from .base import Capability, Output


class Shy(Capability):
    name = "shy"
    description = "Turn away and dim, then peek back as the light returns."
    outputs = (Output.MOTION, Output.LIGHT)

    def run(self, body, arguments):
        motion = [
            (0.85, {"base.yaw": -30, "neck.yaw": -18, "shoulder.pitch": 39,
                    "elbow.pitch": -81, "head.pitch": 20}),
            (0.55, {"head.pitch": 20}),
            (0.9, {"neck.yaw": 34, "head.pitch": -9}),  # Peek over the tucked arm.
            (0.35, {"neck.yaw": 34}),
            (0.95, body.pose),
        ]
        dim = {"brightness": 0.35 * body.light["brightness"]}
        light = [(0.85, dim), (0.55, dim), (2.2, body.light)]
        return body.play(motion=motion, light=light)
