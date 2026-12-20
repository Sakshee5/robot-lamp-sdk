"""Public resources selectable by adapter profiles, independent of connected devices."""
from dataclasses import dataclass, field

from behavior_adapter import schemas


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
    "camera.rgb": Stream("camera", "latest_frame", schemas.BGR8),
    "camera.rgbd": Stream("camera", "latest_rgbd", schemas.ALIGNED_RGBD),
    "camera.pointcloud": Stream("camera", "latest_pointcloud", schemas.XYZ_METRES),
    "audio.input": Stream("microphone", "latest_block", schemas.MONO_F32),
    "audio.output": WriteResource("speaker"),
}
