import json
import unittest

from robot_lamp_sdk.adapter import LampAdapter


class TestAdapter(unittest.TestCase):
    def test_handles(self):
        now = 0
        sdk = LampAdapter("test", clock=lambda: now)
        json.dumps(sdk.describe())
        with sdk.open() as session:
            a = session.start("nod", {})
            with self.assertRaises(RuntimeError):
                session.start("nod", {})
            self.assertEqual(a.poll()["status"], "running")
            now = 20
            self.assertEqual(a.poll()["status"], "completed")
            b = session.start("aim_light_at", dict(x=.4, y=.6, aspect=1.5))
            a.cancel()
            self.assertEqual(b.poll()["status"], "running")
        self.assertEqual(b.poll()["status"], "cancelled")
        with self.assertRaises(ValueError):
            session.start("nod", {})

    def test_no_calibration(self):
        self.assertNotIn("aim_light_at", LampAdapter("test", calibration=None).describe()["operations"])
