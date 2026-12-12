import json
import unittest
from base64 import b64decode

from robot_lamp_sdk.adapter import CameraAdapter


class TestCamera(unittest.TestCase):
    def test_frame(self):
        camera = CameraAdapter.demo("test")
        json.dumps(camera.describe())
        with camera.open() as session:
            _, frame = session.latest("camera.rgb")
            handle = session.start("capture_frame", {"frame": frame})
            self.assertEqual(handle.poll()["status"], "completed")
            self.assertTrue(b64decode(handle.poll()["result"]["data_base64"]).startswith(b"\x89PNG"))
            with self.assertRaises(RuntimeError), camera.open():
                pass
        with self.assertRaises(ValueError):
            session.latest("camera.rgb")
