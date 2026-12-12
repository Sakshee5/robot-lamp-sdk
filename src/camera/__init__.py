"""Independent color and depth sources."""
from .webcam import Camera
from .realsense import RealSense
from .snapshot import Snapshot

__all__ = ["Camera", "RealSense", "Snapshot"]
