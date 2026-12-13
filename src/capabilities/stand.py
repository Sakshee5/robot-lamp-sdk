from .base import BodyCapability


class Stand(BodyCapability):
    name = "stand"
    description = "Straighten up and hold the upright pose."

    def run(self, body, arguments):
        return body.play(motion=[(1.2, {joint: 0 for joint in body.pose})])
