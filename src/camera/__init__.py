"""Independent color and depth sources."""
from .webcam import Camera
from .simulated import DemoCamera
from .realsense import RealSense

__all__ = ["Camera", "DemoCamera", "RealSense"]
