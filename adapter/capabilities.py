"""One operation catalog for the entire robot. Discovery never starts a device."""
from dataclasses import dataclass

from ..body.aiming import IMAGE_POINT
from .resources import RESOURCES


@dataclass(frozen=True)
class Operation:
    resources: tuple[str, ...]
    input: str = "empty.v1"
    output: str = "playback.v1"
    native: str | None = None
    description: str | None = None


MOTION = ("lamp.motion",)
LIGHT = ("lamp.led",)
GESTURE = MOTION + LIGHT
ALL_OUTPUTS = GESTURE + ("audio.output",)

ROBOT_OPERATIONS = {
    "move_joints": Operation(MOTION, "joint-targets.v1"),
    "look_at": Operation(
        ("camera.rgb", "lamp.motion"), "image-point.v1", native="aim_light_at",
        description="Orient the shade toward a normalized image point.",
    ),
    "aim_light_at": Operation(
        ("camera.rgb", "lamp.motion"), "image-point.v1",
        description="Aim at a normalized image point using the live camera aspect ratio.",
    ),
    "set_light": Operation(LIGHT, "light.v1"),
    "stop": Operation(ALL_OUTPUTS),
    "greet_person": Operation(GESTURE, "greeting-target.v1"),
    "nod": Operation(MOTION),
    "stand": Operation(MOTION),
    "neutral": Operation(MOTION),
    "droop": Operation(MOTION),
    "spin": Operation(MOTION),
    "dance_gangnam": Operation(ALL_OUTPUTS),
    "dance_uptown_funk": Operation(ALL_OUTPUTS),
    "dance_stayin_alive": Operation(ALL_OUTPUTS),
    "excited": Operation(MOTION),
    "curious": Operation(MOTION),
    "shy": Operation(GESTURE),
    "idle_shift": Operation(MOTION, "idle-shift.v1"),
    "sway": Operation(MOTION),
    "blink": Operation(LIGHT),
    "pulse": Operation(LIGHT),
    "capture_frame": Operation(("camera.rgb",), output="timestamped-png.v1"),
    "greet_image": Operation(
        ("camera.rgb", *GESTURE), "image-point.v1", native="greet_person",
        description="Turn toward a normalized image point, blink, then return to rest.",
    ),
    "stream_audio": Operation(("audio.output",), output="audio-stream.v1"),
    "play_audio": Operation(("audio.output",), "mono-f32.v1", "empty.v1"),
}


def operations_for(robot, names, resources):
    publish_all = names is None
    if publish_all:
        names = list(ROBOT_OPERATIONS)
    if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
        raise ValueError("Expected a list of robot capabilities")
    operations = {}
    for name in names:
        if name in operations:
            raise ValueError(f"Duplicate robot capability {name}")
        spec = ROBOT_OPERATIONS.get(name)
        command = robot.capabilities.get(spec.native or name) if spec else None
        if command is None or (spec.input == "image-point.v1" and robot.body.calibration is None):
            if publish_all:
                continue
            raise ValueError(f"Unavailable robot capability {name}")
        # Native stop also silences the speaker whenever one is configured.
        required = GESTURE if name == "stop" and robot.speaker is None else spec.resources
        missing = set(required).difference(resources)
        if missing:
            if publish_all:
                continue
            raise ValueError(f"{name} requires {', '.join(sorted(missing))}")
        info = {
            "input": spec.input, "output": spec.output,
            "claims": {key: RESOURCES[key].access for key in required},
            "description": spec.description or command.description,
        }
        if name in ("play_audio", "stream_audio"):
            info["sample_rate"] = robot.speaker.sample_rate
        if name == "stream_audio" and getattr(robot.speaker, "drainable", False) is True:
            info["drainable"] = True
        if name != "stream_audio":
            info["parameters"] = IMAGE_POINT if spec.input == "image-point.v1" else command.parameters
        operations[name] = info
    return operations
