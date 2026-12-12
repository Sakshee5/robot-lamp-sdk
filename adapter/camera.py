"""One shared camera session. The default source never touches a webcam."""
from base64 import b64encode
from contextlib import contextmanager

import cv2

from .. import Camera, DemoCamera
from .resources import RESOURCES


class Snapshot:
    def __init__(self, frame):
        height, width = frame.shape[:2]
        scale = min(1, 640 / width, 480 / height)
        if scale < 1:
            frame = cv2.resize(frame, (max(1, round(width*scale)), max(1, round(height*scale))))
        ok, data = cv2.imencode(".png", frame)
        if not ok:
            raise RuntimeError("PNG encoding failed")
        self.result = {"mime_type": "image/png", "aspect": width / height,
                       "data_base64": b64encode(data).decode("ascii")}

    def poll(self):
        return {"status": "completed", "result": self.result}

    def cancel(self):
        pass  # Already complete.


class Session:
    def __init__(self, readers):
        self.readers = readers
        self.closed = False

    def latest(self, stream):
        if self.closed or stream not in self.readers:
            raise ValueError("Inactive or unknown stream")
        return self.readers[stream]()

    def start(self, name, arguments):
        if self.closed or "camera.rgb" not in self.readers or name != "capture_frame" or set(arguments) != {"frame"}:
            raise ValueError("Expected capture_frame with one checked frame")
        return Snapshot(arguments["frame"])


class CameraAdapter:
    def __init__(self, robot_id, *, device=None, source=None, resources=None):
        if source is not None and device is not None:
            raise ValueError("Choose one camera source")
        self.robot_id = robot_id
        self.camera = source if source is not None else (DemoCamera() if device is None else Camera(device))
        self.readers = {}
        for name, spec in RESOURCES.items():
            if spec.device != "camera" or resources is not None and name not in resources:
                continue
            reader = getattr(self.camera, spec.method, None)
            if callable(reader):
                self.readers[name] = reader
            elif resources is not None:
                raise ValueError(f"Selected camera cannot provide {name}")
        if not self.readers:
            raise ValueError("No supported camera resources")
        self._open = False

    def describe(self):
        streams = {key: {"output": RESOURCES[key].schema,
                         "claims": {"camera.session": "read", key: RESOURCES[key].access}}
                   for key in self.readers}
        operations = {}
        if "camera.rgb" in streams:
            operations["capture_frame"] = {"input": "checked-frame.v1", "output": "png.v1",
                                           "claims": streams["camera.rgb"]["claims"]}
        return {"version": 1, "robot_id": self.robot_id, "provider": "camera",
                "synthetic": isinstance(self.camera, DemoCamera),
                "resources": ["camera.session", *streams], "streams": streams,
                "operations": operations}

    @contextmanager
    def open(self):
        if self._open:
            raise RuntimeError("Camera already open")
        self._open = True
        session = Session(self.readers)
        try:
            with self.camera.open():
                yield session
        finally:
            session.closed = True
            self._open = False
