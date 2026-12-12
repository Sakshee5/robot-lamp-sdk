"""Verify native driver work without a connected camera or the native library."""
import unittest
from threading import Event
from unittest.mock import MagicMock, call, patch

import numpy as np

from robot_lamp_sdk.camera import RealSense


class RealSenseTests(unittest.TestCase):
    def test_configured_products_share_one_capture(self):
        for rgbd in (False, True):
            for pointcloud in (False, True):
                with self.subTest(rgbd=rgbd, pointcloud=pointcloud):
                    self.check_capture(rgbd, pointcloud)

    def check_capture(self, rgbd, pointcloud):
        rs = MagicMock()
        config = rs.config.return_value
        pipeline = rs.pipeline.return_value
        frames = MagicMock()
        pair = rs.align.return_value.process.return_value
        color = np.zeros((2, 3, 3), np.uint8)
        frames.get_color_frame.return_value.get_data.return_value = color
        pair.get_color_frame.return_value.get_data.return_value = color
        depth = pair.get_depth_frame.return_value
        depth.get_data.return_value = np.full((2, 3), 500, np.uint16)
        depth.get_units.return_value = .001
        vertices = np.ones((6, 3), np.float32)
        rs.pointcloud.return_value.calculate.return_value.get_vertices.return_value = vertices

        # Deliver one frameset. Later polls time out until the worker closes.
        sent = Event()

        def next_frame(timeout):
            if sent.is_set():
                Event().wait(.01)
                return False, None
            sent.set()
            return True, frames

        pipeline.try_wait_for_frames.side_effect = next_frame
        camera = RealSense("123", rgbd=rgbd, pointcloud=pointcloud)
        with patch.dict("sys.modules", pyrealsense2=rs), camera.open():
            stamp, bgr = camera.latest_frame()
            np.testing.assert_array_equal(bgr, color)
            if rgbd:
                observed, (image, metres) = camera.latest_rgbd()
                self.assertEqual(stamp, observed)
                self.assertIs(image, bgr)
                np.testing.assert_allclose(metres, .5)
            else:
                with self.assertRaisesRegex(RuntimeError, "disabled"):
                    camera.latest_rgbd()
                depth.get_data.assert_not_called()
                depth.get_units.assert_not_called()
            if pointcloud:
                rs.pointcloud.return_value.calculate.assert_not_called()
                observed, xyz = camera.latest_pointcloud()
                self.assertEqual(stamp, observed)
                np.testing.assert_array_equal(xyz, vertices.reshape(color.shape))
                rs.pointcloud.return_value.calculate.assert_called_once_with(depth)
            else:
                with self.assertRaisesRegex(RuntimeError, "disabled"):
                    camera.latest_pointcloud()
                rs.pointcloud.assert_not_called()

        config.enable_device.assert_called_once_with("123")
        expected = [call(rs.stream.color, 640, 480, rs.format.bgr8, 30)]
        if rgbd or pointcloud:
            expected.append(call(rs.stream.depth, 640, 480, rs.format.z16, 30))
            rs.align.return_value.process.assert_called_once_with(frames)
        else:
            rs.align.assert_not_called()
            frames.get_depth_frame.assert_not_called()
        self.assertEqual(config.enable_stream.call_args_list, expected)
        pipeline.start.assert_called_once_with(config)
        pipeline.stop.assert_called_once()
        with self.assertRaises(RuntimeError):
            camera.latest_frame()
