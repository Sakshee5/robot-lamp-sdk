"""Bind a profile to a robot without opening devices."""
import re
from pathlib import Path

import yaml

from ..camera import Camera, DemoCamera, RealSense
from ..audio import Microphone, Speaker
from .providers.body import LampAdapter
from .providers.audio import AudioAdapter
from .providers.camera import CameraAdapter
from .resources import RESOURCES


def _device(options):
    value = options.get("device")
    if value is None or type(value) is int and value >= 0 or isinstance(value, str) and value.strip():
        return value
    raise ValueError("Expected a device index or name")


def _camera(options, resources):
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
        return RealSense(serial, rgbd="camera.rgbd" in resources,
                         pointcloud="camera.pointcloud" in resources)
    raise ValueError("Expected camera type demo, webcam with optional device, or realsense with optional serial")


def _resources(device, names):
    if not isinstance(names, list) or not names or not all(isinstance(n, str) for n in names):
        raise ValueError(f"{device}.resources must be a nonempty list of names")
    if len(set(names)) != len(names):
        raise ValueError(f"Duplicate resource under {device}")
    for name in names:
        if name not in RESOURCES:
            raise ValueError(f"Unknown resource {name}")
        if RESOURCES[name].device != device:
            raise ValueError(f"{name} belongs under {RESOURCES[name].device}, got {device}")
    return names


def load_profile(path, robot):
    if not re.fullmatch("[a-z][a-z0-9_]*", robot):
        raise ValueError("Invalid robot ID")
    path = Path(path)
    if path == Path("demo"):
        return robot, [LampAdapter(robot), CameraAdapter.demo(robot)]
    if path == Path("desk"):
        path = Path(__file__).parent / "profiles/desk.yaml"
    config = yaml.safe_load(path.read_text(encoding="utf8"))
    if not isinstance(config, dict) or not config:
        raise ValueError("Expected at least one hardware device")
    adapters = []
    for name, settings in config.items():
        if name not in ("body", "camera", "microphone", "speaker"):
            raise ValueError(f"Unknown device {name}")
        if not isinstance(settings, dict):
            raise ValueError(f"Expected device settings for {name}")
        options = settings.copy()
        resources = _resources(name, options.pop("resources", None))
        if name == "body":
            if options.get("type") != "simulated" or options.keys() - {"type", "capabilities"}:
                raise ValueError("Expected a simulated body with a list of capabilities")
            capabilities = options.get("capabilities", [])
            if not isinstance(capabilities, list):
                raise ValueError("Expected body.capabilities to be a list")
            adapters.append(LampAdapter(robot, resources=resources, capabilities=capabilities))
        elif name == "camera":
            source = _camera(options, resources)
            adapters.append(CameraAdapter(robot, source=source, resources=resources))
        else:
            if options.keys() - {"device", "sample_rate"}:
                raise ValueError(f"Unknown settings for {name}")
            rate = options.get("sample_rate", 48000)
            if type(rate) is not int or not 8000 <= rate <= 192000:
                raise ValueError("Expected sample_rate in 8000..192000 Hz")
            driver = Microphone if name == "microphone" else Speaker
            resource, = resources
            adapters.append(AudioAdapter(robot, resource, driver(_device(options), rate)))
    return robot, adapters
