from .base import BodyCapability


class Blink(BodyCapability):
    name = "blink"
    description = "Flash off and on, then restore the starting brightness."

    def run(self, body, arguments):
        low, high = {"brightness": 0}, {"brightness": 1}
        return body.play(light=[(0, low), (0.18, low), (0, high), (0.18, high), (0, body.light)])
