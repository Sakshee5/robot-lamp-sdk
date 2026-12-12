import unittest
from contextlib import contextmanager
from threading import Thread
from time import monotonic, sleep
from unittest.mock import patch
from pathlib import Path

from robot_lamp_sdk import Robot
from robot_lamp_sdk.adapter import LampAdapter, connect, load_profile
from robot_lamp_sdk.adapter.service import server


@contextmanager
def running(*providers):
    with server("test", providers, 0) as host:
        worker = Thread(target=host.serve_forever, args=(.01,))
        worker.start()
        try:
            yield host.server_address[1]
        finally:
            host.shutdown()
            worker.join()


class RobotTests(unittest.TestCase):
    def test_native_api_combines_devices(self):
        with Robot(camera="demo") as robot:
            self.assertEqual(robot.camera.latest_frame()[1].shape, (240, 320, 3))
            robot.execute("nod", {})
            robot.execute("set_light", {"brightness": .3})
            self.assertEqual(robot.state()["motion"], "nod")
            self.assertEqual(robot.state()["led"]["brightness"], .3)
        self.assertIsNone(robot.state()["motion"])

    def test_profile_enforces_claims(self):
        for value in ["dance_gangnam", "unknown", "stop", "nod, nod", "set_light"]:
            config = f"body: {{type: simulated, resources: [lamp.motion], capabilities: [{value}]}}"
            with self.subTest(value=value), patch.object(Path, "read_text", return_value=config):
                with self.assertRaises(ValueError):
                    load_profile("test.yaml", "test")
        config = "body: {type: simulated, resources: [lamp.led], capabilities: [blink]}"
        with patch.object(Path, "read_text", return_value=config):
            _, (lamp,) = load_profile("test.yaml", "test")
        self.assertEqual(set(lamp.describe()["operations"]), {"blink"})
        self.assertFalse(lamp.describe()["streams"])
        with lamp.open() as session:
            with self.assertRaises(ValueError):
                session.latest("lamp.state")
            with self.assertRaises(ValueError):
                session.start("pulse", {})

    def test_remote_independent_handles_and_cross_client_exclusion(self):
        clock = 0
        lamp = LampAdapter("test", clock=lambda: clock)
        self.assertEqual(lamp.operations["dance_gangnam"]["claims"],
                         {"lamp.led": "write", "lamp.motion": "write"})
        with running(lamp) as port:
            provider, = connect("test", port)
            with provider.open() as a, provider.open() as b:
                nod = a.start("nod", {})
                blink = a.start("blink", {})
                self.assertEqual(b.latest("lamp.state")[1]["motion"], "nod")
                with self.assertRaisesRegex(RuntimeError, "busy"):
                    b.start("spin", {})
                nod.cancel()
                self.assertEqual(blink.poll()["status"], "running")
                with self.assertRaisesRegex(RuntimeError, "busy"):
                    b.start("dance_gangnam", {})
                blink.cancel()
                dance = b.start("dance_gangnam", {})
                nod.cancel()
                self.assertEqual(dance.poll()["status"], "running")
                clock = 120
                self.assertEqual(dance.poll()["status"], "completed")
                self.assertEqual(dance.poll()["result"]["action"], "dance_gangnam")
                with self.assertRaises(RuntimeError):
                    b.start("set_light", {"brightness": 5})

    def test_disconnect_cancels_only_that_clients_outputs(self):
        with running(LampAdapter("test", clock=lambda: 0)) as port:
            provider, = connect("test", port)
            with provider.open() as a:
                blink = a.start("blink", {})
                with provider.open() as b:
                    b.start("nod", {})
                deadline = monotonic() + 2
                while a.latest("lamp.state")[1]["motion"] and monotonic() < deadline:
                    sleep(.01)
                self.assertIsNone(a.latest("lamp.state")[1]["motion"])
                self.assertEqual(blink.poll()["status"], "running")
