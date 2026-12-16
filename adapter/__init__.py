"""A single robot manifest for all configured components."""
from .providers import RobotAdapter
from .profile import load_profile
from .resources import RESOURCES
from .transport.client import connect

__all__ = ["RobotAdapter", "RESOURCES", "connect", "load_profile"]
