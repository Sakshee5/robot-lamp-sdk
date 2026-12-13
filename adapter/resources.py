"""Public resources selectable by adapter profiles, independent of connected devices."""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Stream:
    device: str
    method: str
    schema: str
    access: str = field(default="read", init=False)


@dataclass(frozen=True)
class WriteResource:
    """Operations declare the commands and schemas for this device."""
    device: str
    access: str = field(default="write", init=False)


RESOURCES: dict[str, Stream | WriteResource] = {
    "lamp.motion": WriteResource("body"),
    "lamp.led": WriteResource("body"),
    "lamp.state": Stream("body", "latest_state", "lamp-state.v1"),
    "camera.rgb": Stream("camera", "latest_frame", "bgr8.v1"),
    "camera.rgbd": Stream("camera", "latest_rgbd", "aligned-rgbd.v1"),
    "camera.pointcloud": Stream("camera", "latest_pointcloud", "xyz-metres.v1"),
    "audio.input": Stream("microphone", "latest_block", "mono-f32.v1"),
    "audio.output": WriteResource("speaker"),
}

BODY_RESOURCES = tuple(name for name, spec in RESOURCES.items() if spec.device == "body")
