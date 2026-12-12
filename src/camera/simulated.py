from math import sin
from contextlib import contextmanager
from time import monotonic

import cv2
import numpy as np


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
