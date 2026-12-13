from .base import BodyCapability


class Pulse(BodyCapability):
    name = "pulse"
    description = "Fade to dark, up to full, then back to the starting brightness."

    def run(self, body, arguments):
        return body.play(light=[(0.55, {"brightness": 0}), (0.8, {"brightness": 1}), (0.55, body.light)])
