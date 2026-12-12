"""One shared camera session. The default source never touches a webcam."""
from base64 import b64encode
from contextlib import contextmanager
from math import sin
from time import monotonic

import cv2
import numpy as np

from .camera import Camera


class DemoCamera:
    """A moving orange marker for end-to-end tests without hardware."""
    def __init__(self, clock=monotonic):
        self.clock = clock

    @contextmanager
    def open(self):
        yield self

    def latest_frame(self):
        now = self.clock()
        x = int(160 + 72 * sin(now * .75))
        frame = np.full((240, 320, 3), (50, 38, 30), dtype=np.uint8)
        cv2.rectangle(frame, (x - 20, 100), (x + 20, 145), (30, 125, 248), -1)
        cv2.rectangle(frame, (x + 20, 110), (x + 32, 132), (30, 125, 248), 4)
        return now, frame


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
    def __init__(self, camera):
        self.camera = camera
        self.closed = False

    def latest(self, stream):
        if self.closed or stream != "camera.rgb":
            raise ValueError("Inactive or unknown stream")
        return self.camera.latest_frame()

    def start(self, name, arguments):
        if self.closed or name != "capture_frame" or set(arguments) != {"frame"}:
            raise ValueError("Expected capture_frame with one checked frame")
        return Snapshot(arguments["frame"])


class CameraAdapter:
    def __init__(self, robot_id, *, device=None, source=None):
        if source is not None and device is not None:
            raise ValueError("Choose one camera source")
        self.robot_id = robot_id
        self.camera = source if source is not None else (DemoCamera() if device is None else Camera(device))
        self._open = False

    def describe(self):
        return {"version": 1, "robot_id": self.robot_id, "provider": "camera",
                "resources": ["camera.session"],
                "streams": {"camera.rgb": {"output": "bgr8.v1", "claims": {"camera.session": "read"}}},
                "operations": {"capture_frame": {"input": "checked-frame.v1", "output": "png.v1",
                                                 "claims": {"camera.session": "read"}}}}

    @contextmanager
    def open(self):
        if self._open:
            raise RuntimeError("Camera already open")
        self._open = True
        session = Session(self.camera)
        try:
            with self.camera.open():
                yield session
        finally:
            session.closed = True
            self._open = False
