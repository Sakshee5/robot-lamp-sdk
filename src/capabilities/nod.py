from .base import Capability, Output


class Nod(Capability):
    name = "nod"
    description = "Dip the shade and lift it back in acknowledgment."
    outputs = (Output.MOTION,)

    def run(self, body, arguments):
        pitch = body.pose["head.pitch"]
        # At the lower-facing stop, start the nod in the opposite direction.
        excursion = pitch + 22 if pitch < 15 else pitch - 22
        return body.play(motion=[(0.45, {"head.pitch": excursion}), (0.5, {"head.pitch": pitch})])
