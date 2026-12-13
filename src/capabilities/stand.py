from .base import Capability, Output


class Stand(Capability):
    name = "stand"
    description = "Straighten up and hold the upright pose."
    outputs = (Output.MOTION,)

    def run(self, body, arguments):
        return body.play(motion=[(1.2, {joint: 0 for joint in body.pose})])
