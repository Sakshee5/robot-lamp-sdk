from .base import Capability, Output


class Stop(Capability):
    name = "stop"
    description = "Freeze the current pose and brightness."
    outputs = (Output.MOTION, Output.LIGHT)

    def run(self, body, arguments):
        return body.play(motion=[(0, body.pose)], light=[(0, body.light)])
