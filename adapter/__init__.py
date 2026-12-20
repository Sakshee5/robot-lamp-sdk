"""A single robot manifest for all configured components."""
from .providers import RobotAdapter
from .profile import load_profile
from .resources import RESOURCES
from .transport.client import connect as _connect

__all__ = ["RobotAdapter", "RESOURCES", "connect", "load_profile"]


def connect(robot, port=8764, *, config=None):
    """Resolve local manifests for offline inspection or discover a running service."""
    if port is None:
        return load_profile(f"{robot}/{config}")[1]
    return _connect(robot, port, config=config)
