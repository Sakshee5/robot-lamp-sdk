"""Translate native output tracks into controller claims, without duplicating scores."""
from ..body.aiming import IMAGE_POINT
from ..capabilities.definitions import Output


OUTPUT_RESOURCE = {Output.MOTION: "lamp.motion", Output.LIGHT: "lamp.led"}
INPUTS = {"aim_light_at": "image-point.v1", "set_light": "light.v1",
          "move_joints": "joint-targets.v1", "greet_person": "greeting-target.v1"}


def operations_for(lamp, names, resources):
    available = {name: cap for name, cap in lamp.capabilities.items()
                 if name != "aim_light_at" or lamp.calibration is not None}
    if names is None:
        names = list(available)
    if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
        raise ValueError("Expected a list of body capabilities")
    operations = {}
    for name in names:
        if name not in available:
            raise ValueError(f"Unavailable body capability {name}")
        if name in operations:
            raise ValueError(f"Duplicate body capability {name}")
        cap = available[name]
        claims = {OUTPUT_RESOURCE[output]: "write" for output in cap.outputs}
        missing = claims.keys() - set(resources)
        if missing:
            raise ValueError(f"{name} requires {', '.join(sorted(missing))}")
        operations[name] = {
            "input": INPUTS.get(name, "empty.v1"), "output": "playback.v1",
            "claims": claims, "description": cap.description,
            "parameters": IMAGE_POINT if name == "aim_light_at" else cap.parameters,
        }
    return operations
