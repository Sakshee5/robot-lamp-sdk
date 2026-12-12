"""Public resources selectable by adapter profiles, independent of connected devices."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Resource:
    device: str
    method: str | None
    schema: str
    access: str = "read"


RESOURCES = {
    "lamp.motion": Resource("body", None, "joint-motion.v1", "write"),
    "lamp.led": Resource("body", None, "light.v1", "write"),
    "lamp.state": Resource("body", "state", "lamp-state.v1"),
    "camera.rgb": Resource("camera", "latest_frame", "bgr8.v1"),
    "camera.rgbd": Resource("camera", "latest_rgbd", "aligned-rgbd.v1"),
    "camera.pointcloud": Resource("camera", "latest_pointcloud", "xyz-metres.v1"),
    "audio.input": Resource("microphone", "latest_block", "mono-f32.v1"),
    "audio.output": Resource("speaker", "play", "mono-f32.v1", "write"),
}

BODY_RESOURCES = tuple(name for name, spec in RESOURCES.items() if spec.device == "body")
