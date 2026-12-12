"""Expose SDK devices as named streams and operations."""
from .profile import load_profile
from .providers.audio import AudioAdapter
from .providers.camera import CameraAdapter
from .resources import RESOURCES
from .transport.client import connect

__all__ = ["AudioAdapter", "CameraAdapter", "RESOURCES", "connect", "load_profile"]
