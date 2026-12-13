"""Bind a profile to a robot without opening devices."""
import re
from pathlib import Path

import yaml

from ..robot import Robot
from .providers import RobotAdapter
from .resources import RESOURCES


def _device(options):
    value = options.get("device")
    if value is None or type(value) is int and value >= 0 or isinstance(value, str) and value.strip():
        return value
    raise ValueError("Expected a device index or name")


def _camera(options, resources):
    kind = options.get("type")
    if kind == "webcam" and options.keys() <= {"type", "device"}:
        return kind, {"device": _device(options)}
    if kind == "realsense" and options.keys() <= {"type", "serial"}:
        serial = options.get("serial")
        if serial is not None and (not isinstance(serial, str) or not serial.strip()):
            raise ValueError("RealSense serial must be a quoted string")
        return kind, {"serial": serial, "rgbd": "camera.rgbd" in resources,
                      "pointcloud": "camera.pointcloud" in resources}
    raise ValueError("Expected camera type webcam with optional device, or realsense with optional serial")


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


def load_profile(path):
    """Use the parent folder as the robot ID for every hardware configuration."""
    path = Path(path)
    robot = path.parent.name
    if not re.fullmatch("[a-z][a-z0-9_]*", robot):
        raise ValueError("Expected a robot ID folder, e.g. lamp_noodle/laptop")
    if len(path.parts) == 2 and path.suffix in ("", ".yaml") and not path.is_file():
        path = Path(__file__).parent / "profiles" / path.with_suffix(".yaml")
    if path.suffix != ".yaml":
        raise ValueError(f"Robot profile not found: {path}")
    config = yaml.safe_load(path.read_text(encoding="utf8"))
    if not isinstance(config, dict) or not config:
        raise ValueError("Expected at least one hardware device")
    explicit = "capabilities" in config
    capabilities = config.pop("capabilities", [])
    devices = {"body": None}
    selected = {}
    for name, settings in config.items():
        if name not in ("body", "camera", "microphone", "speaker"):
            raise ValueError(f"Unknown device {name}")
        if not isinstance(settings, dict):
            raise ValueError(f"Expected device settings for {name}")
        options = settings.copy()
        selected[name] = _resources(name, options.pop("resources", None))
        if name == "body":
            if options.get("type") != "simulated" or options.keys() - {"type", "capabilities"}:
                raise ValueError("Expected a simulated body with optional capabilities")
            if "capabilities" in options:
                if explicit:
                    raise ValueError("Declare capabilities only once at robot level")
                capabilities = options["capabilities"]
            devices["body"] = options["type"]
        elif name == "camera":
            devices["camera"], devices["camera_options"] = _camera(options, selected[name])
        else:
            if options.keys() - {"device", "sample_rate"}:
                raise ValueError(f"Unknown settings for {name}")
            rate = options.get("sample_rate", 48000)
            if type(rate) is not int or not 8000 <= rate <= 192000:
                raise ValueError("Expected sample_rate in 8000..192000 Hz")
            devices[name] = {"device": _device(options), "sample_rate": rate}

    resources = [key for keys in selected.values() for key in keys]
    if capabilities == "all":
        capabilities = None
    elif not isinstance(capabilities, list):
        raise ValueError("Expected capabilities to be 'all' or a list")
    elif not explicit:
        # Older profiles enabled these calls implicitly with their device resources.
        if "camera.rgb" in resources:
            capabilities.append("capture_frame")
        if "audio.output" in resources:
            capabilities.append("audio.output")
    provider = RobotAdapter(robot, robot=Robot(**devices), resources=resources, capabilities=capabilities)
    return robot, [provider]
