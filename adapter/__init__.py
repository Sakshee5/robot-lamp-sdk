"""A robot namespace with selectable body, camera and audio providers."""
from .profile import load_profile
from .providers.audio import AudioAdapter
from .providers.body import Calibration, LampAdapter, viewer_model
from .providers.camera import CameraAdapter
from .resources import RESOURCES
from .transport.client import connect

__all__ = ["AudioAdapter", "Calibration", "CameraAdapter", "LampAdapter",
           "RESOURCES", "connect", "load_profile", "viewer_model"]
