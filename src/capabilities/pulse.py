from .base import Capability, Output


class Pulse(Capability):
    name = "pulse"
    description = "Fade to dark, up to full, then back to the starting brightness."
    outputs = (Output.LIGHT,)

    def run(self, body, arguments):
        return body.play(light=[(0.55, {"brightness": 0}), (0.8, {"brightness": 1}), (0.55, body.light)])
