import json
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
from base64 import b64decode

from robot_lamp_sdk import Robot
from robot_lamp_sdk.adapter import RobotAdapter
from robot_lamp_sdk.camera.webcam import Camera, default_webcam


class TestCamera(unittest.TestCase):
    def test_select_integrated_webcam_by_directshow_name(self):
        devices = [SimpleNamespace(index=0, name="Intel(R) RealSense(TM) 435 RGB"),
                   SimpleNamespace(index=1, name="USB Webcam"),
                   SimpleNamespace(index=2, name="Integrated IR Camera"),
                   SimpleNamespace(index=3, name="Integrated Webcam")]
        module = MagicMock()
        with patch("sys.platform", "win32"), patch.dict("sys.modules", cv2_enumerate_cameras=module):
            module.enumerate_cameras.return_value = devices
            self.assertEqual(default_webcam(), 3)
            module.enumerate_cameras.return_value = devices[:2]
            self.assertEqual(default_webcam(), 1)
            module.enumerate_cameras.return_value = devices[:1]
            with self.assertRaisesRegex(RuntimeError, "No webcam"):
                default_webcam()

    def test_explicit_zero_bypasses_auto_selection(self):
        with patch("robot_lamp_sdk.camera.webcam.default_webcam") as select, \
                patch("cv2.VideoCapture") as capture:
            capture.return_value.isOpened.return_value = False
            with self.assertRaisesRegex(RuntimeError, "cannot open webcam 0"), Camera(0).open():
                self.fail()
            select.assert_not_called()
            self.assertEqual(capture.call_args.args[0], 0)

    def test_frame(self):
        source = MagicMock()
        source.latest_frame.return_value = (1., np.zeros((3, 4, 3), np.uint8))
        camera = RobotAdapter("test", robot=Robot(body=None, camera=source), resources=["camera.rgb"])
        json.dumps(camera.describe())
        with camera.open() as session:
            handle = session.start("capture_frame", {})
            source.latest_frame.assert_called_once_with()
            self.assertEqual(handle.poll()["status"], "completed")
            self.assertEqual(handle.poll()["result"]["timestamp"], 1.)
            self.assertTrue(b64decode(handle.poll()["result"]["data_base64"]).startswith(b"\x89PNG"))
            with self.assertRaises(ValueError):
                session.start("capture_frame", {"frame": source.latest_frame.return_value[1]})
            with self.assertRaises(RuntimeError), camera.open():
                pass
        with self.assertRaises(ValueError):
            session.latest("camera.rgb")
