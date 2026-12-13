from ..utils.validation import fields, number
from .base import Capability, Output


class SetLight(Capability):
    name = "set_light"
    description = ("Set bulb brightness from 0 to 1, its RGB hex color, or both. "
                   "Omitted settings keep their current values.")
    parameters = fields({
        "brightness": {**number(0, 1), "examples": [0.5], "description": "0 is off and 1 is full brightness."},
        "color": {"type": "string", "pattern": "^#[0-9a-fA-F]{6}$",
                  "description": "Enter a hex color such as #ffdc9e for warm white."},
    }, minimum=1)
    outputs = (Output.LIGHT,)

    def run(self, body, arguments):
        return body.play(light=[(0, arguments)])
