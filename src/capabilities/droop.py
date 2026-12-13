from .base import Capability


class Droop(Capability):
    name = "droop"
    description = "Lower the shade into a slouch and hold it."

    def run(self, body, arguments):
        return body.play(motion=[(1.4, {"shoulder.pitch": 40, "elbow.pitch": -91, "head.pitch": 31})])
