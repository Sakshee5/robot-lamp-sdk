import json
import unittest
from dataclasses import asdict
from unittest.mock import MagicMock, patch

import numpy as np

from robot_lamp_sdk import Calibration, Robot
from robot_lamp_sdk.adapter import RESOURCES, RobotAdapter
from robot_lamp_sdk.adapter.capabilities import ROBOT_OPERATIONS
from robot_lamp_sdk.utils.validation import check_schema, validate


def devices(**options):
    camera = MagicMock(spec=["open", "latest_frame"])
    camera.latest_frame.return_value = (0, np.zeros((20, 30, 3), np.uint8))
    speaker = MagicMock(sample_rate=48000)
    speaker.play.return_value.poll.return_value = {"status": "completed"}
    return Robot(camera=camera, speaker=speaker, **options)


class TestAdapter(unittest.TestCase):
    def test_audio_parameters_describe_required_mono_samples(self):
        robot = devices()
        schema = robot.capabilities["play_audio"].parameters
        check_schema(schema)
        adapter = RobotAdapter("test", robot=robot)
        self.assertEqual(adapter.operations["play_audio"]["parameters"], schema)
        for samples in ([-1, 0, 1], np.array([.25, -.5], dtype=np.float32)):
            args = {"samples": samples}
            validate(args, schema)
            robot.start("play_audio", args)
            robot.speaker.play.assert_called_with(samples)
        for invalid in ({}, {"samples": []}, {"samples": 0.5}, {"samples": [[0.0]]},
                        {"samples": [1.01]}, {"samples": [float("nan")]}, {"samples": [0], "extra": 1}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                validate(invalid, schema)

    def test_image_operation_descriptions_match_adapter_inputs(self):
        robot = devices()
        operations = RobotAdapter("test", robot=robot).operations
        for name in ("greet_image", "look_at"):
            with self.subTest(name=name):
                self.assertIn("normalized image point", operations[name]["description"])
                self.assertEqual(set(operations[name]["parameters"]["required"]), {"x", "y", "aspect"})
        self.assertIn("lamp-base", robot.capabilities["greet_person"].description)
        self.assertIn("pan and tilt", robot.capabilities["aim_light_at"].description)

    def test_native_aim_and_greeting_names_are_private_to_sdk(self):
        robot = devices()
        adapter = RobotAdapter("test", robot=robot)
        with adapter.open() as session:
            for name in ("aim_light_at", "greet_person"):
                with self.subTest(name=name):
                    self.assertIn(name, robot.capabilities)
                    self.assertNotIn(name, adapter.describe()["operations"])
                    with self.assertRaisesRegex(ValueError, f"Unavailable robot capability {name}"):
                        RobotAdapter("test", robot=robot, capabilities=[name])
                    with self.assertRaisesRegex(ValueError, "unknown operation"):
                        session.start(name, {})

    def test_greet_image_projects_target_for_native_greeting(self):
        robot = devices(clock=lambda: 0)
        point = {"x": .4, "y": .6, "aspect": 1.5}
        target = robot.body.calibration.project(**point)
        adapter = RobotAdapter("test", robot=robot)
        with adapter.open() as session, patch.object(robot, "start", wraps=robot.start) as start:
            session.start("greet_image", point)
            start.assert_called_once_with("greet_person", {"target": target})
            self.assertEqual(robot.state()["motion"], "greet_person")

    def test_image_point_schema_requires_positive_aspect(self):
        operations = RobotAdapter("test", robot=devices()).operations
        for name in ("look_at", "greet_image"):
            schema = operations[name]["parameters"]
            check_schema(schema)
            self.assertEqual(schema["properties"]["aspect"]["exclusiveMinimum"], 0)
            validate({"x": .5, "y": .5, "aspect": .75}, schema)
            for aspect in (0, -1):
                with self.subTest(name=name, aspect=aspect), self.assertRaisesRegex(ValueError, "aspect"):
                    validate({"x": .5, "y": .5, "aspect": aspect}, schema)

    def test_only_streams_declare_readers_and_schemas(self):
        robot = Robot(camera="realsense", camera_options={"rgbd": True, "pointcloud": True},
                      microphone=True, speaker=True)
        adapter = RobotAdapter("test", robot=robot)
        for name, spec in RESOURCES.items():
            with self.subTest(resource=name):
                if spec.access == "write":
                    self.assertEqual(asdict(spec), {"device": spec.device, "access": "write"})
                    self.assertNotIn(name, adapter.streams)
                else:
                    self.assertEqual(adapter.streams[name]["output"], spec.schema)
                    self.assertEqual(adapter.readers[name], getattr(getattr(robot, spec.device), spec.method))

    def test_state_timestamp_and_pose_use_one_clock_read(self):
        clock = MagicMock(return_value=12.5)
        adapter = RobotAdapter("test", robot=Robot(clock=clock))
        with adapter.open() as session:
            clock.reset_mock()
            stamp, state = session.latest("lamp.state")
            clock.assert_called_once_with()
            self.assertEqual(session.latest("body.posture")[1], {"is_neutral": state["is_neutral"]})
            self.assertEqual(stamp, 12.5)
            self.assertEqual(state, adapter.robot.state())

    def test_speaker_requires_playback_support(self):
        robot = Robot(speaker=object())
        self.assertNotIn("audio.output", RobotAdapter("test", robot=robot).resources)
        with self.assertRaisesRegex(ValueError, "cannot provide audio.output"):
            RobotAdapter("test", robot=robot, resources=["audio.output"])

    def test_claims_match_every_published_command_including_instant_changes(self):
        robot = devices(clock=lambda: 0)
        adapter = RobotAdapter("test", robot=robot)
        lamp = robot.body
        self.assertEqual(set(adapter.operations), set(ROBOT_OPERATIONS))
        examples = {
            "play_audio": {"samples": [.25]},
            "move_joints": {"joints": {"base.yaw": 10}},
            "greet_image": {"x": .4, "y": .6, "aspect": 1.5},
            "look_at": {"x": .55, "y": .6, "aspect": 1.5},
            "set_light": {"brightness": .2},
        }
        with adapter.open() as session:
            for name, operation in adapter.operations.items():
                with self.subTest(command=name):
                    robot.speaker.reset_mock()
                    robot.camera.reset_mock()
                    motion, light = lamp.motion, lamp.light
                    session.start(name, examples.get(name, {}))
                    expected = {}
                    if lamp.motion is not motion:
                        expected["lamp.motion"] = "write"
                    if lamp.light is not light:
                        expected["lamp.led"] = "write"
                    if robot.camera.latest_frame.called:
                        expected["camera.rgb"] = "read"
                    if robot.speaker.play.called or robot.speaker.stop.called or robot.speaker.stream.called:
                        expected["audio.output"] = "write"
                    self.assertEqual(operation["claims"], expected)

    def test_native_only_command_is_usable_but_never_published_implicitly(self):
        robot = Robot(clock=lambda: 0)
        robot.capabilities["custom"] = robot.capabilities["nod"]
        self.assertEqual(robot.start("custom").poll()["status"], "running")
        self.assertNotIn("custom", RobotAdapter("test", robot=robot).operations)
        with self.assertRaisesRegex(ValueError, "Unavailable robot capability custom"):
            RobotAdapter("test", robot=robot, capabilities=["custom"])

    def test_handles(self):
        now = 0
        sdk = RobotAdapter("test", robot=devices(clock=lambda: now))
        json.dumps(sdk.describe())
        with sdk.open() as session:
            first = session.start("nod", {})
            now = .2
            pose = session.latest("lamp.state")[1]["joints_deg"]
            a = session.start("nod", {})
            self.assertEqual(session.latest("lamp.state")[1]["joints_deg"], pose)
            self.assertEqual(first.poll()["status"], "cancelled")
            first.cancel()
            self.assertEqual(a.poll()["status"], "running")
            now = 20
            self.assertEqual(a.poll()["status"], "completed")
            b = session.start("look_at", dict(x=.4, y=.6, aspect=1.5))
            a.cancel()
            self.assertEqual(b.poll()["status"], "running")
        self.assertEqual(b.poll()["status"], "cancelled")
        with self.assertRaises(ValueError):
            session.start("nod", {})

    def test_replacement_matches_interactive_robot(self):
        now = 0.
        adapter = RobotAdapter("test", robot=devices(clock=lambda: now))
        with devices() as robot, adapter.open() as session:
            robot.body.clock = lambda: now
            for now, name, args in [
                (0., "nod", {}), (.2, "nod", {}), (.3, "blink", {}),
                (.4, "spin", {}), (.5, "dance_gangnam", {}), (.7, "nod", {}),
                (.8, "set_light", {"brightness": .4}), (1., "stop", {}),
            ]:
                with self.subTest(action=name, time=now):
                    receipt = robot.execute(name, args)
                    self.assertEqual(session.start(name, args).poll()["result"], receipt)
                    self.assertEqual(session.latest("lamp.state")[1], robot.state())

    def test_invalid_command_does_not_interrupt_playback(self):
        with RobotAdapter("test", robot=Robot(clock=lambda: 0)).open() as session:
            nod = session.start("nod", {})
            with self.assertRaises(ValueError):
                session.start("move_joints", {"joints": {"unknown": 1}})
            self.assertEqual(nod.poll()["status"], "running")
            nod.cancel()
            self.assertIsNone(session.latest("lamp.state")[1]["motion"])

    def test_finished_playback_is_not_retroactively_cancelled(self):
        now = 0
        with RobotAdapter("test", robot=devices(clock=lambda: now)).open() as session:
            first = session.start("nod", {})
            now = 10
            second = session.start("nod", {})
            first.cancel()
            self.assertEqual(first.poll()["status"], "completed")
            self.assertEqual(second.poll()["status"], "running")

    def test_no_calibration(self):
        self.assertNotIn("look_at", RobotAdapter("test", robot=devices(calibration=None)).describe()["operations"])

    def test_native_and_served_commands_share_playback_and_calibration(self):
        calibration = Calibration(distance_m=.8)
        robot = devices(clock=lambda: 0, calibration=calibration)
        adapter = RobotAdapter("test", robot=robot)
        point = dict(x=.3, y=.5, aspect=1.5)
        with adapter.open() as session:
            first = robot.start("nod")
            aim = session.start("look_at", point)
            self.assertEqual(first.poll()["status"], "cancelled")
            target = robot.state()["aim_target"]
            for key, value in calibration.project(**point).items():
                self.assertEqual(target[key], value)
            robot.execute("nod")
            aim.cancel()
            self.assertEqual(aim.poll()["status"], "cancelled")
            self.assertEqual(session.latest("lamp.state")[1]["motion"], "nod")
            last = robot.start("blink")
        self.assertEqual(last.poll()["status"], "cancelled")

    def test_partial_replacement_finishes_only_remaining_track(self):
        now = 0.
        with devices(clock=lambda: now) as robot:
            dance = robot.start("dance_gangnam")
            robot.execute("nod")
            self.assertEqual(dance.poll()["status"], "running")
            now = 120.
            self.assertEqual(dance.poll()["status"], "cancelled")
            self.assertFalse(robot.body._playing)
