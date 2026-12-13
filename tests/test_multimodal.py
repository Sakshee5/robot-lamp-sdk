"""Run the actual WAV decoder and speaker callbacks without opening hardware."""
import unittest
import wave
from importlib.resources import files
from unittest.mock import MagicMock, patch

import numpy as np

from robot_lamp_sdk import Robot
from robot_lamp_sdk.adapter import RobotAdapter, load_profile
from robot_lamp_sdk.audio import Speaker


RECORDINGS = {
    "dance_gangnam": "gangnam-hook.wav",
    "dance_stayin_alive": "stayin-alive.wav",
    "dance_uptown_funk": "uptown-funk.wav",
}


class DanceTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.
        self.driver = MagicMock()
        self.driver.CallbackStop = StopIteration
        self.driver.OutputStream.side_effect = lambda **kwargs: MagicMock()
        driver = patch("robot_lamp_sdk.audio.speaker._driver", return_value=self.driver)
        driver.start()
        self.addCleanup(driver.stop)

    def test_each_dance_plays_the_matching_recording_until_both_tracks_finish(self):
        for rate in (44100, 48000):
            with Robot(speaker=Speaker(sample_rate=rate), clock=lambda: self.now) as robot:
                for action, filename in RECORDINGS.items():
                    with self.subTest(action=action, rate=rate):
                        with files("robot_lamp_sdk.audio").joinpath("assets", filename).open("rb") as stream:
                            with wave.open(stream, "rb") as wav:
                                seconds = wav.getnframes() / wav.getframerate()
                                raw = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
                        handle = robot.start(action)
                        self.assertEqual(robot.state()["motion"], action)
                        self.assertEqual(robot.state()["light_effect"], action)
                        self.assertAlmostEqual(handle.receipt["duration_s"], seconds, delta=.005)
                        audio = self.driver.OutputStream.call_args.kwargs
                        self.assertEqual(audio["samplerate"], rate)
                        size = round(seconds * rate)
                        data = np.zeros((size, 1), np.float32)
                        with self.assertRaises(StopIteration):
                            audio["callback"](data, size, None, None)
                        # Every 10 ms falls on a common input and output sample.
                        np.testing.assert_allclose(data[::rate // 100, 0], raw[::441] / 32768, atol=1e-6)
                        self.assertGreater(np.max(np.abs(data)), .01)
                        self.now += handle.receipt["duration_s"] + .1
                        self.assertEqual(handle.poll()["status"], "running")
                        audio["finished_callback"]()
                        self.assertEqual(handle.poll()["status"], "completed")

    def test_cancel_and_stop_preserve_replacement_audio(self):
        with Robot(speaker=True, clock=lambda: 0) as robot:
            dance = robot.start("dance_gangnam")
            replacement = robot.start("play_audio", {"samples": [.1, .2]})
            dance.cancel()
            self.assertEqual(dance.poll()["status"], "cancelled")
            self.assertEqual(replacement.poll()["status"], "running")
            self.assertIsNone(robot.state()["motion"])
            self.assertIsNone(robot.state()["light_effect"])
            second = robot.start("dance_stayin_alive")
            self.assertEqual(replacement.poll()["status"], "cancelled")
            robot.execute("stop")
            self.assertEqual(second.poll()["status"], "cancelled")
            self.assertIsNone(robot.state()["motion"])
            self.assertIsNone(robot.state()["light_effect"])

    def test_failed_start_cleans_up_and_invalid_arguments_leave_playback_alone(self):
        with Robot(speaker=True, clock=lambda: 0) as robot:
            playing = robot.start("dance_gangnam")
            with self.assertRaises(ValueError):
                robot.start("dance_stayin_alive", {"extra": 42})
            self.assertEqual(self.driver.OutputStream.call_count, 1)
            self.assertEqual(playing.poll()["status"], "running")
            with patch.object(robot.body, "start", side_effect=RuntimeError("body offline")):
                with self.assertRaisesRegex(RuntimeError, "body offline"):
                    robot.start("dance_uptown_funk")
            self.assertTrue(robot.speaker._playback.cancelled)
            self.assertEqual(robot.state()["motion"], "dance_gangnam")

    def test_audio_failure_cancels_owned_motion_and_lighting(self):
        with Robot(speaker=True, clock=lambda: 0) as robot:
            dance = robot.start("dance_stayin_alive")
            self.driver.OutputStream.call_args.kwargs["finished_callback"]()
            with self.assertRaisesRegex(RuntimeError, "Speaker playback failed"):
                dance.poll()
            self.assertIsNone(robot.state()["motion"])
            self.assertIsNone(robot.state()["light_effect"])


class CrossDeviceTests(unittest.TestCase):
    def test_image_aim_checks_live_geometry_before_replacing_motion(self):
        camera = MagicMock()
        robot = Robot(camera=camera, clock=lambda: 0)
        nod = robot.start("nod")
        point = {"x": .5, "y": .5, "aspect": 4/3}
        camera.latest_frame.return_value = (0, np.zeros((36, 64, 3), np.uint8))
        with self.assertRaisesRegex(ValueError, "aspect"):
            robot.start("aim_light_at", point)
        camera.latest_frame.side_effect = RuntimeError("camera offline")
        with self.assertRaisesRegex(RuntimeError, "camera offline"):
            robot.start("aim_light_at", point)
        self.assertEqual(nod.poll()["status"], "running")
        with self.assertRaisesRegex(ValueError, "camera"):
            Robot().start("aim_light_at", point)
        robot.start("aim_light_at", {"right_deg": 1, "down_deg": 0})
        self.assertEqual(camera.latest_frame.call_count, 2)

    def test_profile_omits_unavailable_operations_and_rejects_explicit_requests(self):
        bare = RobotAdapter("desk")
        self.assertIn("nod", bare.operations)
        self.assertNotIn("aim_light_at", bare.operations)
        self.assertNotIn("capture_frame", bare.operations)
        for dance in RECORDINGS:
            self.assertNotIn(dance, bare.operations)
        config = "body: {type: simulated, resources: [lamp.motion, lamp.led]}\n"
        for action in ["aim_light_at", "dance_gangnam"]:
            with patch("pathlib.Path.read_text", return_value=config + f"capabilities: [{action}]"):
                with self.assertRaisesRegex(ValueError, action):
                    load_profile("desk/test.yaml")
        config += "camera: {type: webcam, resources: [camera.rgb]}\ncapabilities: [aim_light_at]"
        with patch("pathlib.Path.read_text", return_value=config):
            _, (provider,) = load_profile("desk/test.yaml")
            self.assertEqual(set(provider.operations), {"aim_light_at"})
            self.assertEqual(provider.operations["aim_light_at"]["claims"],
                             {"camera.rgb": "read", "lamp.motion": "write"})
