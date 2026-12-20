import unittest

import numpy as np
from contextlib import contextmanager
from threading import Thread
from time import monotonic, sleep
from unittest.mock import MagicMock, patch
from pathlib import Path

from robot_lamp_sdk import Calibration, Robot
from behavior_adapter import connect
from robot_lamp_sdk.adapter import RobotAdapter, load_profile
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


def simulated(*, width=4, height=3, **options):
    camera = MagicMock(spec=["open", "latest_frame"])
    camera.latest_frame.return_value = (0, np.zeros((height, width, 3), np.uint8))
    speaker = MagicMock(sample_rate=48000)
    speaker.play.return_value.poll.return_value = {"status": "completed"}
    return Robot(camera=camera, speaker=speaker, **options)


class RobotTests(unittest.TestCase):
    def test_repeat_image_aim_preserves_arrival_and_reports_settled_target(self):
        now = 0.
        robot = simulated(clock=lambda: now)
        center = dict(x=.5, y=.5, aspect=4/3)
        first = robot.execute("aim_light_at", center)
        self.assertFalse(first["already_at_target"])
        for step in range(1, 30):
            now = first["duration_s"] * step / 30
            again = robot.execute("aim_light_at", center)
            self.assertAlmostEqual(now + again["duration_s"], first["duration_s"])
        now = first["duration_s"]
        settled = robot.state()
        self.assertIsNone(settled["motion"])
        repeat = robot.start("aim_light_at", center)
        self.assertTrue(repeat.receipt["already_at_target"])
        self.assertEqual(repeat.receipt["duration_s"], 0)
        self.assertEqual(repeat.poll()["status"], "completed")
        self.assertEqual(robot.state(), settled)
        correction = robot.execute("aim_light_at", {**center, "x": .53})
        self.assertGreater(correction["duration_s"], 0)
        self.assertLess(correction["duration_s"], .12)

    def test_repeated_relative_aim_rejects_partial_move_at_neck_limit(self):
        now = 0.
        robot = Robot(clock=lambda: now)
        for _ in range(5):
            now += robot.execute("aim_light_at", dict(right_deg=15, down_deg=0))["duration_s"]
        before = robot.state()
        self.assertEqual(before["joints_deg"]["neck.yaw"], -75)
        with self.assertRaisesRegex(ValueError, "aim_light_at.*neck.yaw"):
            robot.execute("aim_light_at", dict(right_deg=15, down_deg=5))
        now += 1
        self.assertEqual(robot.state(), before)

    def test_unreachable_commands_fail_before_replacing_outputs(self):
        robot = simulated(width=16, height=9, clock=lambda: 0)
        motion = robot.start("aim_light_at", dict(x=.25, y=.6, aspect=16/9))
        light = robot.start("pulse")
        before = robot.state()
        near = dict(x=-.15, y=0, z=.725)
        for name, args, reason in [
            ("aim_light_at", dict(right_deg=80, down_deg=0), "neck.yaw"),
            ("aim_light_at", dict(right_deg=1, down_deg=60), "head.pitch"),
            ("aim_light_at", near, "emitter"),
            ("greet_person", {"target": near}, "emitter"),
            ("aim_light_at", dict(x=-.2, y=0, z=.4), "joint limit"),
            ("aim_light_at", dict(x=.5, y=.5, aspect=0), "aspect"),
        ]:
            with self.subTest(name=name, args=args):
                with self.assertRaisesRegex(ValueError, f"{name}.*{reason}"):
                    robot.execute(name, args)
                self.assertEqual(robot.state(), before)
                self.assertEqual(motion.poll()["status"], "running")
                self.assertEqual(light.poll()["status"], "running")

    def test_every_capability_rejects_invalid_arguments_by_name(self):
        robot = simulated(clock=lambda: 0)
        before = robot.state()
        for name in robot.capabilities:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, name):
                robot.execute(name, {"unknown": 1})
        self.assertEqual(robot.state(), before)

    def test_unreachable_image_aim_propagates_through_service(self):
        lamp = RobotAdapter("test", robot=simulated(clock=lambda: 0, calibration=Calibration(distance_m=.03)))
        with running(lamp) as port:
            provider, = connect("test", port)
            with provider.open() as session:
                nod = session.start("nod", {})
                with self.assertRaisesRegex(RuntimeError, "aim_light_at.*Unreachable"):
                    session.start("look_at", dict(x=.5, y=.5, aspect=4/3))
                self.assertEqual(nod.poll()["status"], "running")

    def test_rest_requires_both_operations_locally_and_remotely(self):
        for names in ([], ["droop"], ["neutral"]):
            provider = RobotAdapter("test", capabilities=names)
            with self.subTest(names=names):
                self.assertFalse(provider.describe()["rest_control"])
                with provider.open() as local:
                    for attempt in (local.adopt_rest, lambda: local.set_rest(True), lambda: local.set_rest(False)):
                        with self.assertRaisesRegex(ValueError, "Rest control is unavailable"):
                            attempt()
                with running(provider) as port:
                    remote, = connect("test", port)
                    with remote.open() as session:
                        for attempt in (session.adopt_rest, lambda: session.set_rest(True), lambda: session.set_rest(False)):
                            with self.assertRaisesRegex(RuntimeError, "Rest control is unavailable"):
                                attempt()
                self.assertIsNone(provider.robot.rest_owner)

    def test_rest_is_scoped_to_the_advertising_provider(self):
        lamp = RobotAdapter("test", name="lamp", capabilities=["droop", "neutral"], resources=["lamp.motion"])
        other = RobotAdapter("test", name="other", capabilities=["blink"], resources=["lamp.led"])
        with running(other, lamp) as port:
            first, second = connect("test", port)
            with first.open() as unsupported, second.open() as supported:
                with self.assertRaisesRegex(RuntimeError, "Rest control is unavailable"):
                    unsupported.set_rest(True)
                supported.set_rest(True)
                self.assertTrue(supported.adopt_rest())
                self.assertIsNone(other.robot.rest_owner)
                supported.set_rest(False)

    def test_rest_closes_drivers_and_excludes_other_clients(self):
        microphone = MagicMock(sample_rate=48000)
        robot = simulated(microphone=microphone)
        adapter = RobotAdapter("test", robot=robot)
        initial = robot.state()["led"]
        with running(adapter) as port:
            remote, = connect("test", port)
            with remote.open() as owner, remote.open() as other:
                owner.set_rest(True)
                owner.set_rest(True)
                for device in (robot.camera, microphone, robot.speaker):
                    device.open.return_value.__exit__.assert_called_once()
                self.assertEqual(other.latest("lamp.state")[1]["led"]["brightness"], 0)
                for attempt in (lambda: other.latest("camera.rgb"), lambda: other.read_since("audio.input", None),
                                lambda: other.start("capture_frame", {}), lambda: other.start("neutral", {}),
                                lambda: other.set_rest(False), lambda: owner.start("nod", {})):
                    with self.assertRaisesRegex(RuntimeError, "sleeping"):
                        attempt()
                owner.start("droop", {})
                owner.start("neutral", {})
                owner.set_rest(False)
                self.assertEqual(robot.state()["led"], initial)
                other.latest("camera.rgb")
                for device in (robot.camera, microphone, robot.speaker):
                    self.assertEqual(device.open.call_count, 2)

    def test_disconnect_stays_private_until_wake(self):
        robot = simulated()
        with running(RobotAdapter("test", robot=robot)) as port:
            remote, = connect("test", port)
            with remote.open() as owner:
                owner.set_rest(True)
            with remote.open() as replacement:
                with self.assertRaisesRegex(RuntimeError, "sleeping"):
                    replacement.latest("camera.rgb")
                deadline = monotonic() + 2
                while not replacement.adopt_rest():
                    self.assertLess(monotonic(), deadline)
                    sleep(.01)
                replacement.set_rest(False)
                replacement.latest("camera.rgb")

    def test_failed_wake_rolls_back_devices_and_keeps_access_blocked(self):
        robot = simulated()
        with running(RobotAdapter("test", robot=robot)) as port:
            remote, = connect("test", port)
            with remote.open() as owner:
                owner.set_rest(True)
                robot.speaker.open.side_effect = RuntimeError("missing speaker")
                with self.assertRaisesRegex(RuntimeError, "missing speaker"):
                    owner.set_rest(False)
                with self.assertRaisesRegex(RuntimeError, "sleeping"):
                    owner.latest("camera.rgb")
                self.assertEqual(robot.camera.open.return_value.__exit__.call_count, 2)
                robot.speaker.open.side_effect = None
                owner.set_rest(False)

    def test_native_api_combines_devices(self):
        camera = MagicMock()
        with Robot(camera=camera) as robot:
            camera.open.assert_called_once()
            self.assertIs(robot.camera, camera)
            robot.execute("nod")
            robot.execute("set_light", {"brightness": .3})
            self.assertEqual(robot.state()["motion"], "nod")
            self.assertEqual(robot.state()["led"]["brightness"], .3)
        self.assertIsNone(robot.state()["motion"])

    def test_profile_enforces_claims(self):
        for value in ["dance_gangnam", "unknown", "stop", "nod, nod", "set_light"]:
            config = f"capabilities: [{value}]\nbody: {{type: simulated, resources: [lamp.motion]}}"
            with self.subTest(value=value), patch.object(Path, "read_text", return_value=config):
                with self.assertRaises(ValueError):
                    load_profile("test/test.yaml")
        config = "capabilities: [blink]\nbody: {type: simulated, resources: [lamp.led]}"
        with patch.object(Path, "read_text", return_value=config):
            _, (lamp,) = load_profile("test/test.yaml")
        self.assertEqual(set(lamp.describe()["operations"]), {"blink"})
        self.assertFalse(lamp.describe()["streams"])
        with lamp.open() as session:
            with self.assertRaises(ValueError):
                session.latest("lamp.state")
            with self.assertRaises(ValueError):
                session.start("pulse", {})

    def test_remote_restarts_and_cross_client_replacement(self):
        clock = 0
        lamp = RobotAdapter("test", robot=simulated(clock=lambda: clock))
        self.assertEqual(lamp.operations["dance_gangnam"]["claims"],
                         {"lamp.led": "write", "lamp.motion": "write", "audio.output": "write"})
        with running(lamp) as port:
            provider, = connect("test", port)
            with provider.open() as a, provider.open() as b:
                first = a.start("nod", {})
                nod = a.start("nod", {})
                self.assertEqual(first.poll()["status"], "cancelled")
                blink = a.start("blink", {})
                self.assertEqual(b.latest("lamp.state")[1]["motion"], "nod")
                spin = b.start("spin", {})
                nod.cancel()
                self.assertEqual(nod.poll()["status"], "cancelled")
                self.assertEqual(spin.poll()["status"], "running")
                self.assertEqual(a.latest("lamp.state")[1]["motion"], "spin")
                self.assertEqual(blink.poll()["status"], "running")
                dance = b.start("dance_gangnam", {})
                blink.cancel()
                self.assertEqual(blink.poll()["status"], "cancelled")
                self.assertEqual(spin.poll()["status"], "cancelled")
                self.assertEqual(dance.poll()["status"], "running")
                clock = 120
                self.assertEqual(dance.poll()["status"], "completed")
                self.assertEqual(dance.poll()["result"]["action"], "dance_gangnam")
                with self.assertRaises(RuntimeError):
                    b.start("set_light", {"brightness": 5})

    def test_partial_replacement_and_stop(self):
        with running(RobotAdapter("test", robot=simulated(clock=lambda: 0))) as port:
            provider, = connect("test", port)
            with provider.open() as a, provider.open() as b:
                dance = a.start("dance_gangnam", {})
                nod = b.start("nod", {})
                self.assertEqual(dance.poll()["status"], "running")
                self.assertEqual(b.latest("lamp.state")[1]["light_effect"], "dance_gangnam")
                dance.cancel()
                self.assertEqual(dance.poll()["status"], "cancelled")
                self.assertIsNone(b.latest("lamp.state")[1]["light_effect"])
                self.assertEqual(b.latest("lamp.state")[1]["motion"], "nod")
                blink = b.start("blink", {})
                self.assertEqual(a.start("stop", {}).poll()["status"], "completed")
                self.assertEqual(nod.poll()["status"], "cancelled")
                self.assertEqual(blink.poll()["status"], "cancelled")

    def test_disconnect_cancels_only_that_clients_outputs(self):
        with running(RobotAdapter("test", robot=simulated(clock=lambda: 0))) as port:
            provider, = connect("test", port)
            with provider.open() as a:
                with provider.open() as b:
                    b.start("dance_gangnam", {})
                    blink = a.start("blink", {})
                deadline = monotonic() + 2
                while a.latest("lamp.state")[1]["motion"] and monotonic() < deadline:
                    sleep(.01)
                self.assertIsNone(a.latest("lamp.state")[1]["motion"])
                self.assertEqual(a.latest("lamp.state")[1]["light_effect"], "blink")
                self.assertEqual(blink.poll()["status"], "running")
