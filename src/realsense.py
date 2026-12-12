"""Capture aligned color, metric depth and XYZ from a single RealSense frameset."""
from contextlib import contextmanager
from threading import Event, Thread
from time import monotonic

import numpy as np


class RealSense:
    def __init__(self, serial=None):
        self.serial = serial
        self._open = False
        self._sample = None
        self._error = None

    @contextmanager
    def open(self):
        if self._open:
            raise RuntimeError("RealSense already open")
        try:
            import pyrealsense2 as rs
        except ImportError as exc:
            raise RuntimeError("Install hardware-sdk[realsense]") from exc
        pipeline, config = rs.pipeline(), rs.config()
        if self.serial:
            config.enable_device(self.serial)
        config.enable_stream(rs.stream.color, 640, 480, rs.format.bgr8, 30)
        config.enable_stream(rs.stream.depth, 640, 480, rs.format.z16, 30)
        align, cloud = rs.align(rs.stream.color), rs.pointcloud()
        stop, ready = Event(), Event()

        def capture():
            try:
                while not stop.is_set():
                    ok, frames = pipeline.try_wait_for_frames(250)
                    if not ok:
                        continue
                    stamp = monotonic()
                    pair = align.process(frames)
                    color, depth = pair.get_color_frame(), pair.get_depth_frame()
                    if not color or not depth:
                        continue
                    bgr = np.asanyarray(color.get_data()).copy()
                    metres = np.asanyarray(depth.get_data()).astype(np.float32)
                    metres *= depth.get_units()
                    points = cloud.calculate(depth)
                    xyz = np.asanyarray(points.get_vertices()).view(np.float32).reshape(bgr.shape).copy()
                    self._sample = stamp, bgr, metres, xyz
                    ready.set()
            except Exception as exc:
                self._error = exc
                ready.set()

        self._error = None
        worker = Thread(target=capture, name="realsense")
        pipeline.start(config)
        self._open = True
        try:
            worker.start()
            if not ready.wait(5):
                raise RuntimeError("No synchronized RealSense frames")
            self._latest()
            yield self
        finally:
            stop.set()
            if worker.ident is not None:
                worker.join()
            self._sample = None
            self._open = False
            pipeline.stop()

    def _latest(self):
        sample = self._sample
        if self._error:
            raise RuntimeError(str(self._error)) from self._error
        if sample is None or monotonic() - sample[0] > 3:
            raise RuntimeError("No recent RealSense frames")
        return sample

    def latest_frame(self):
        stamp, bgr, _, _ = self._latest()
        return stamp, bgr

    def latest_rgbd(self):
        stamp, bgr, depth, _ = self._latest()
        return stamp, (bgr, depth)

    def latest_pointcloud(self):
        stamp, _, _, xyz = self._latest()
        return stamp, xyz
