"""Publish native mono input or playback with the configured sample rate."""
import numpy as np

from ...robot import Robot
from ..resources import RESOURCES
from . import Provider


class AudioAdapter(Provider):
    def __init__(self, robot_id, name, device=None, *, robot=None):
        spec = RESOURCES.get(name)
        if spec is None or spec.device not in ("microphone", "speaker"):
            raise ValueError("Unknown audio resource")
        if robot is None:
            robot = Robot(body=None, **{spec.device: device})
        super().__init__(robot_id, robot, spec.device, name)
        self.resources = [name]
        info = {"sample_rate": self.device.sample_rate, "claims": {name: spec.access}}
        if spec.access == "read":
            self.readers[name] = getattr(self.device, spec.method)
            self.streams[name] = dict(info, output=spec.schema)
        else:
            self.operations[name] = dict(info, input=spec.schema, output="empty.v1")

    def start(self, name, arguments):
        if set(arguments) != {"samples"}:
            raise ValueError("Expected audio.output with samples")
        samples = arguments["samples"]
        if isinstance(samples, np.ndarray) and samples.dtype != np.float32:
            raise ValueError("Expected mono float32 audio")
        return self.device.play(samples)
