"""Encode the already-open camera's latest color frame once for all viewers."""
from threading import Lock
from time import monotonic

import cv2


class CameraPreview:
    def __init__(self, read):
        self.read = read
        self.lock = Lock()
        self.stamp = self.jpeg = None

    def clear(self):
        with self.lock:
            self.stamp = self.jpeg = None

    def frame(self):
        with self.lock:
            stamp, image = self.read()
            if monotonic() - stamp > 1:
                raise RuntimeError("Waiting for a fresh camera frame")
            if stamp != self.stamp:
                if isinstance(image, tuple):  # The color plane of a published RGB-D pair.
                    image = image[0]
                ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 80])
                if not ok:
                    raise RuntimeError("Camera encoding failed")
                self.jpeg = encoded.tobytes()
                self.stamp = stamp
            return self.jpeg
