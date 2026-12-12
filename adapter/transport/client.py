"""Controller-side providers for a same-machine hardware service."""
import socket
from contextlib import contextmanager
from threading import Lock

import numpy as np

from ..providers.camera import Snapshot
from .wire import receive, send


class Connection:
    def __init__(self, robot, file):
        self.robot = robot
        self.file = file
        self.lock = Lock()

    def request(self, action, name=None, arrays=()):
        with self.lock:
            try:
                send(self.file, {"robot_id": self.robot, "action": action, "name": name}, arrays)
                reply, buffers = receive(self.file)
            except (OSError, EOFError) as exc:
                self.file.close()
                raise RuntimeError(f"{self.robot}: hardware connection lost") from exc
        if "error" in reply:
            raise RuntimeError(f"{self.robot}: {reply['error']}")
        return reply, buffers

    def discover(self):
        reply, _ = self.request("describe")
        return reply["providers"]


@contextmanager
def _connection(robot, port):
    with socket.create_connection(("127.0.0.1", port), timeout=3) as sock:
        with sock.makefile("rwb") as file:
            yield Connection(robot, file)


class RemotePlayback:
    def __init__(self, connection, state):
        self.connection = connection
        self.state = state

    def poll(self):
        if self.state["status"] == "running":
            self.state, _ = self.connection.request("poll", "audio.output")
        return self.state

    def cancel(self):
        if self.state["status"] == "running":
            self.state, _ = self.connection.request("cancel", "audio.output")


class RemoteSession:
    def __init__(self, connection, manifest):
        self.connection = connection
        self.manifest = manifest
        self.playback = None

    def latest(self, stream):
        if stream not in self.manifest["streams"]:
            raise ValueError(f"Unknown stream {stream}")
        reply, arrays = self.connection.request("latest", stream)
        payload = tuple(arrays) if stream == "camera.rgbd" else arrays[0]
        return reply["timestamp"], payload

    def start(self, name, arguments):
        if self.connection.file.closed or name not in self.manifest["operations"]:
            raise ValueError("Inactive or unknown operation")
        # Encode the exact checked image locally. Never re-fetch a newer frame.
        if name == "capture_frame" and set(arguments) == {"frame"}:
            return Snapshot(arguments["frame"])
        if name == "audio.output" and set(arguments) == {"samples"}:
            if self.playback and self.playback.poll()["status"] == "running":
                raise RuntimeError("Speaker is busy")
            samples = np.asarray(arguments["samples"], dtype="<f4")
            if samples.ndim != 1 or not samples.size:
                raise ValueError("Expected a nonempty mono audio block")
            state, _ = self.connection.request("start", name, (samples,))
            self.playback = RemotePlayback(self.connection, state)
            return self.playback
        raise ValueError(f"Invalid arguments for {name}")


class RemoteProvider:
    def __init__(self, robot, port, manifest):
        self.robot = robot
        self.port = port
        self.manifest = manifest

    def describe(self):
        return self.manifest

    @contextmanager
    def open(self):
        with _connection(self.robot, self.port) as connection:
            if self.manifest not in connection.discover():
                raise RuntimeError("Hardware inventory changed after discovery")
            yield RemoteSession(connection, self.manifest)


def connect(robot, port=8764):
    """Discover providers in a running namespace without opening physical devices."""
    with _connection(robot, port) as connection:
        return [RemoteProvider(robot, port, m) for m in connection.discover()]
