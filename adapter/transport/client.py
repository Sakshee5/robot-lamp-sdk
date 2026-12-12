"""Controller-side providers for a same-machine robot service."""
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

    def request(self, action, name=None, arrays=(), **fields):
        with self.lock:
            try:
                send(self.file, {"robot_id": self.robot, "action": action, "name": name, **fields}, arrays)
                reply, buffers = receive(self.file)
            except (OSError, EOFError) as exc:
                self.file.close()
                raise RuntimeError(f"{self.robot}: robot connection lost") from exc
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


class RemoteOperation:
    def __init__(self, connection, reply):
        self.connection = connection
        self.key = reply["handle"]
        self.state = reply["state"]

    def _update(self, action):
        if self.state["status"] == "running":
            reply, _ = self.connection.request(action, handle=self.key)
            self.state = reply["state"]

    def poll(self):
        self._update("poll")
        return self.state

    def cancel(self):
        self._update("cancel")


class RemoteSession:
    def __init__(self, connection, manifest):
        self.connection = connection
        self.manifest = manifest

    def latest(self, stream):
        if stream not in self.manifest["streams"]:
            raise ValueError(f"Unknown stream {stream}")
        reply, arrays = self.connection.request("latest", stream)
        if "state" in reply:
            return reply["timestamp"], reply["state"]
        payload = tuple(arrays) if stream == "camera.rgbd" else arrays[0]
        return reply["timestamp"], payload

    def start(self, name, arguments):
        if self.connection.file.closed or name not in self.manifest["operations"]:
            raise ValueError("Inactive or unknown operation")
        # Encode the exact checked image locally. Never re-fetch a newer frame.
        if name == "capture_frame":
            if set(arguments) != {"frame"}:
                raise ValueError("Expected a checked frame")
            return Snapshot(arguments["frame"])
        arrays = ()
        if name == "audio.output":
            if set(arguments) != {"samples"}:
                raise ValueError("Expected audio samples")
            samples = np.asarray(arguments["samples"], dtype="<f4")
            if samples.ndim != 1 or not samples.size:
                raise ValueError("Expected a nonempty mono audio block")
            arrays, arguments = (samples,), {}
        reply, _ = self.connection.request("start", name, arrays, arguments=arguments)
        return RemoteOperation(self.connection, reply)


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
                raise RuntimeError("Robot inventory changed after discovery")
            yield RemoteSession(connection, self.manifest)


def connect(robot, port=8764):
    """Discover providers in a running namespace without opening physical devices."""
    with _connection(robot, port) as connection:
        return [RemoteProvider(robot, port, m) for m in connection.discover()]
