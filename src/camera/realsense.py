"""Share one RealSense capture pipeline across the requested image products."""
from contextlib import contextmanager
from threading import Event, Lock, Thread
from time import monotonic

import numpy as np


class RealSense:
    """Share color and aligned depth. Materialize XYZ only when requested."""
    def __init__(self, serial=None, *, rgbd=True, pointcloud=True):
        self.serial = serial
        self.rgbd = rgbd
        self.pointcloud = pointcloud
        self._open = False
        self._sample = None
        self._error = None
        self._cloud_lock = Lock()
        self._cloud = None

    @contextmanager
    def open(self):
        if self._open:
            raise RuntimeError("RealSense already open")
        try:
            import pyrealsense2 as rs
        except ImportError as exc:
            raise RuntimeError("RealSense driver unavailable. Run uv sync and check pyrealsense2.") from exc
        pipeline, config = rs.pipeline(), rs.config()
        if self.serial:
            config.enable_device(self.serial)
        config.enable_stream(rs.stream.color, 640, 480, rs.format.bgr8, 30)
        align = None
        if self.rgbd or self.pointcloud:
            # XYZ uses the same color pixel grid even without metric depth output.
            config.enable_stream(rs.stream.depth, 640, 480, rs.format.z16, 30)
            align = rs.align(rs.stream.color)
        self._cloud = rs.pointcloud() if self.pointcloud else None
        stop, ready = Event(), Event()

        def capture():
            try:
                while not stop.is_set():
                    ok, frames = pipeline.try_wait_for_frames(250)
                    if not ok:
                        continue
                    stamp = monotonic()
                    pair = align.process(frames) if align is not None else frames
                    color = pair.get_color_frame()
                    depth = pair.get_depth_frame() if align is not None else None
                    if not color or (align is not None and not depth):
                        continue
                    bgr = np.asanyarray(color.get_data()).copy()
                    metres = None
                    if self.rgbd:
                        metres = np.asanyarray(depth.get_data()).astype(np.float32)
                        metres *= depth.get_units()
                    self._sample = stamp, bgr, metres, depth if self.pointcloud else None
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
                raise RuntimeError("No RealSense frames for the configured streams")
            self._latest()
            yield self
        finally:
            stop.set()
            if worker.ident is not None:
                worker.join()
            with self._cloud_lock:
                self._sample = self._cloud = None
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
        if not self.rgbd:
            raise RuntimeError("RGB-D capture is disabled")
        stamp, bgr, depth, _ = self._latest()
        return stamp, (bgr, depth)

    def latest_pointcloud(self):
        if not self.pointcloud:
            raise RuntimeError("Point cloud capture is disabled")
        with self._cloud_lock:
            stamp, bgr, _, depth = self._latest()
            points = self._cloud.calculate(depth)
            vertices = np.asanyarray(points.get_vertices()).view(np.float32)
            return stamp, vertices.reshape(bgr.shape).copy()
