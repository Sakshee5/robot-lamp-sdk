"""Adapt mono audio capture and playback to the controller interface."""
from contextlib import contextmanager
from threading import Lock

from ..resources import RESOURCES


class PlaybackHandle:
    def __init__(self, playback):
        self.playback = playback

    def poll(self):
        status = "completed" if self.playback.done else "running"
        return {"status": "cancelled" if self.playback.cancelled else status, "result": {}}

    def cancel(self):
        self.playback.cancel()


class AudioSession:
    def __init__(self, name, device):
        self.name = name
        self.method = getattr(device, RESOURCES[name].method)
        self.closed = False
        self.lock = Lock()

    def latest(self, stream):
        if self.closed or self.name != stream or stream != "audio.input":
            raise ValueError("Inactive or unknown stream")
        return self.method()

    def start(self, name, arguments):
        if self.closed or self.name != name or name != "audio.output" or set(arguments) != {"samples"}:
            raise ValueError("Expected audio.output with samples")
        with self.lock:
            return PlaybackHandle(self.method(arguments["samples"]))


class AudioAdapter:
    def __init__(self, robot_id, name, device):
        if name not in RESOURCES or RESOURCES[name].device not in ("microphone", "speaker"):
            raise ValueError("Unknown audio resource")
        self.robot_id = robot_id
        self.name = name
        self.device = device

    def describe(self):
        name = self.name
        result = {"version": 1, "robot_id": self.robot_id, "provider": name,
                  "resources": [name], "streams": {}, "operations": {}}
        spec = RESOURCES[name]
        info = {"sample_rate": self.device.sample_rate, "claims": {name: spec.access}}
        if spec.access == "read":
            result["streams"][name] = dict(info, output=spec.schema)
        else:
            result["operations"][name] = dict(info, input=spec.schema, output="empty.v1")
        return result

    @contextmanager
    def open(self):
        with self.device.open():
            session = AudioSession(self.name, self.device)
            try:
                yield session
            finally:
                session.closed = True
