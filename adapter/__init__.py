"""A single robot manifest for all configured components."""
from .providers import RobotAdapter
from .profile import load_profile
from .providers.audio import AudioAdapter
from ..body.aiming import Calibration
from .providers.body import LampAdapter
from .providers.camera import CameraAdapter
from .resources import RESOURCES
from .transport.client import connect

__all__ = ["AudioAdapter", "Calibration", "CameraAdapter", "LampAdapter",
           "RobotAdapter", "RESOURCES", "connect", "load_profile"]
