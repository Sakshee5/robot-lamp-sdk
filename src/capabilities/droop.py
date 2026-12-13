from .base import Capability, Output


class Droop(Capability):
    name = "droop"
    description = "Lower the shade into a slouch and hold it."
    outputs = (Output.MOTION,)

    def run(self, body, arguments):
        return body.play(motion=[(1.4, {"shoulder.pitch": 40, "elbow.pitch": -91, "head.pitch": 31})])
