"""Load device selections without opening any hardware."""
import re
from pathlib import Path

import yaml

from .. import Camera, DemoCamera, Microphone, RealSense, Speaker
from .audio import AudioAdapter
from .camera import CameraAdapter
from .resources import RESOURCES


def _device(options):
    value = options.get("device")
    if value is None or type(value) is int and value >= 0 or isinstance(value, str) and value.strip():
        return value
    raise ValueError("Expected a device index or name")


def _camera(options):
    kind = options.get("type")
    if kind == "demo" and len(options) == 1:
        return DemoCamera()
    if kind == "webcam" and options.keys() <= {"type", "device"}:
        device = _device(options)
        return Camera(0 if device is None else device)
    if kind == "realsense" and options.keys() <= {"type", "serial"}:
        serial = options.get("serial")
        if serial is not None and (not isinstance(serial, str) or not serial.strip()):
            raise ValueError("RealSense serial must be a quoted string")
        return RealSense(serial)
    raise ValueError("Expected camera type demo, webcam with optional device, or realsense with optional serial")


def load_profile(path, robot):
    """Bind one reusable adapter profile to the requested controller namespace."""
    path = Path(path)
    if not re.fullmatch("[a-z][a-z0-9_]*", robot):
        raise ValueError("Invalid robot ID")
    config = yaml.safe_load(path.read_text(encoding="utf8"))
    if not isinstance(config, dict):
        raise ValueError("Expected a hardware profile")
    selection = config.pop("resources", "all")
    if not config:
        raise ValueError("Expected at least one hardware device")
    selected = None
    if selection != "all":
        if not isinstance(selection, list) or not selection or not all(isinstance(n, str) for n in selection):
            raise ValueError("Expected resources: all or a nonempty list of resource names")
        selected = set(selection)
        if len(selected) != len(selection):
            raise ValueError("Duplicate resource")
        for name in selection:
            if name not in RESOURCES:
                raise ValueError(f"Unknown resource {name}")
            if RESOURCES[name].device not in config:
                raise ValueError(f"{name} requires a configured {RESOURCES[name].device}")
    adapters = []
    for name, options in config.items():
        if name not in {spec.device for spec in RESOURCES.values()}:
            raise ValueError(f"Unknown device {name}")
        names = [key for key, spec in RESOURCES.items()
                 if spec.device == name and (selected is None or key in selected)]
        if not names:
            continue
        if not isinstance(options, dict):
            raise ValueError(f"Expected device settings for {name}")
        if name == "camera":
            adapters.append(CameraAdapter(robot, source=_camera(options), resources=selected))
        elif name in ("microphone", "speaker") and options.keys() <= {"device", "sample_rate"}:
            rate = options.get("sample_rate", 48000)
            if type(rate) is not int or not 8000 <= rate <= 192000:
                raise ValueError("Expected sample_rate in 8000..192000 Hz")
            device = Microphone if name == "microphone" else Speaker
            adapters.append(AudioAdapter(robot, names[0], device(_device(options), rate)))
        else:
            raise ValueError(f"Unknown device or settings for {name}")
    return robot, adapters
