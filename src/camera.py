"""Keep a webcam open and serve its most recent frame."""

from contextlib import contextmanager
from math import sin
import sys
from threading import Event, Lock, Thread
from time import monotonic

import cv2
import numpy as np


class Camera:
    def __init__(self, device):
        self.device = device
        self.lock = Lock()
        self.latest = None
        self.error = "camera is not open"
        self.opened = False

    @contextmanager
    def open(self):
        if self.opened:
            raise ValueError("camera already has a session owner")
        linux = sys.platform.startswith("linux")
        backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_V4L2 if linux else cv2.CAP_ANY
        capture = cv2.VideoCapture(self.device, backend)
        self.opened = True
        stop, first_frame = Event(), Event()

        def read_frames():
            try:
                while not stop.is_set():
                    if not linux:
                        ok, frame = capture.read()
                    else:
                        ready, _ = cv2.VideoCapture.waitAny([capture], timeoutNs=250_000_000)
                        if not ready:
                            continue
                        ok, frame = capture.retrieve()
                    if not ok:
                        raise RuntimeError("camera stopped delivering frames")
                    with self.lock:
                        self.latest = (monotonic(), frame)
                    first_frame.set()
            except Exception as exc:
                with self.lock:
                    self.latest = None
                    self.error = str(exc)
                first_frame.set()

        worker = Thread(target=read_frames, name="webcam")
        try:
            if not capture.isOpened():
                raise RuntimeError(f"cannot open webcam {self.device}")
            worker.start()
            if not first_frame.wait(5):
                raise RuntimeError(f"no frame from webcam {self.device}")
            if self.latest is None:
                raise RuntimeError(self.error)
            yield self
        finally:
            stop.set()
            if worker.ident is not None:
                worker.join()
            capture.release()
            self.opened = False
            with self.lock:
                self.latest = None
                self.error = f"webcam {self.device} is unavailable"

    def latest_frame(self):
        """Return the capture time and shared BGR frame. Consumers must treat it as read-only."""
        with self.lock:
            if self.latest is None:
                raise RuntimeError(self.error)
            timestamp, frame = self.latest
        if monotonic() - timestamp > 3:
            raise RuntimeError("no recent webcam frame")
        return timestamp, frame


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
