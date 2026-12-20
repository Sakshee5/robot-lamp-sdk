import unittest
from contextlib import ExitStack, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from unittest.mock import MagicMock, Mock, patch

import numpy as np

from robot_lamp_sdk import Robot
from robot_lamp_sdk.camera import Camera, RealSense
from robot_lamp_sdk.audio import Microphone, Speaker
from behavior_adapter import connect
from robot_lamp_sdk.adapter import RESOURCES, RobotAdapter, load_profile
from robot_lamp_sdk.adapter.service import server
from behavior_adapter.client import _connection
from behavior_adapter.server import Handler


LAPTOP = Path(__file__).resolve().parents[1] / "adapter/profiles/lamp_noodle/laptop.yaml"


def load_yaml(config):
    with patch.object(Path, "read_text", return_value=config):
        return load_profile(LAPTOP)


@contextmanager
def serving(*providers):
    with server("lamp_noodle", providers, 0) as host:
        worker = Thread(target=host.serve_forever, args=(.01,))
        worker.start()
        try:
            yield host.server_address[1]
        finally:
            host.shutdown()
            worker.join()


class DepthCamera:
    def __init__(self, clock=lambda: 0.):
        self.clock = clock

    @contextmanager
    def open(self):
        yield self

    def latest_frame(self):
        return self.clock(), np.zeros((2, 3, 3), np.uint8)

    def latest_rgbd(self):
        stamp, bgr = self.latest_frame()
        return stamp, (bgr, np.ones(bgr.shape[:2], np.float32))

    def latest_pointcloud(self):
        stamp, bgr = self.latest_frame()
        return stamp, np.ones(bgr.shape, np.float32)


class ServiceTests(unittest.TestCase):
    def test_discovery_returns_protocol_config_and_providers(self):
        provider = RobotAdapter("lamp_noodle")
        with serving(provider) as port, _connection("lamp_noodle", port, None) as connection:
            reply = connection.discover()
            self.assertEqual(set(reply), {"protocol", "config", "providers"})
            self.assertEqual(reply["providers"], [provider.describe()])

    def test_rest_requests_require_a_provider_even_with_one_provider(self):
        provider = RobotAdapter("lamp_noodle")
        with serving(provider) as port, _connection("lamp_noodle", port, None) as connection:
            for action, fields in (("adopt_rest", {}), ("set_rest", {"enabled": True}),
                                   ("set_rest", {"enabled": False})):
                with self.subTest(action=action, **fields), self.assertRaisesRegex(RuntimeError, "provider"):
                    connection.request(action, **fields)

    def test_laptop_serves_everything_except_depth_products(self):
        with patch.object(Camera, "open") as opened:
            namespace, providers = load_profile("lamp_noodle/laptop")
            self.assertEqual(namespace, "lamp_noodle")
            public = set()
            for provider in providers:
                manifest = provider.describe()
                self.assertEqual(manifest["robot_id"], namespace)
                public.update(manifest["resources"])
            self.assertEqual(public, set(RESOURCES) - {"camera.rgbd", "camera.pointcloud"})
            provider, = providers
            self.assertEqual(provider.name, "robot")
            robot = provider.robot
            self.assertIsInstance(robot, Robot)
            expected = (set(robot.capabilities) - {"aim_light_at", "greet_person"}) | {"greet_image", "look_at"}
            self.assertEqual(set(provider.operations), expected)
            self.assertIsInstance(robot.camera, Camera)
            self.assertIsNone(robot.camera.device)
            self.assertIsInstance(robot.microphone, Microphone)
            self.assertIsInstance(robot.speaker, Speaker)
            opened.assert_not_called()

    def test_ordered_microphone_and_streaming_speaker_over_loopback(self):
        mic = RobotAdapter("lamp_noodle", name="mic", robot=Robot(body=None, microphone=True))
        out = RobotAdapter("lamp_noodle", robot=Robot(body=None, speaker=True))
        driver = MagicMock()

        def push(value):
            block = np.full((960, 1), value, np.float32)
            driver.InputStream.call_args.kwargs["callback"](block, len(block), None, None)

        driver.InputStream.return_value.__enter__.side_effect = lambda: push(0)
        with patch("robot_lamp_sdk.audio.microphone._driver", return_value=driver), \
                patch("robot_lamp_sdk.audio.speaker._driver", return_value=driver), serving(mic, out) as port:
            source, sink = connect("lamp_noodle", port)
            with source.open() as reader, sink.open() as writer:
                cursor, blocks = reader.read_since("audio.input", None)
                self.assertFalse(blocks)
                push(.1)
                push(.2)
                end, blocks = reader.read_since("audio.input", cursor)
                self.assertEqual(end, cursor + 2)
                np.testing.assert_allclose([b[0] for b in blocks], [.1, .2])
                self.assertEqual(reader.read_since("audio.input", end), (end, ()))
                for i in range(26):
                    push(0)
                with self.assertRaisesRegex(RuntimeError, "overrun"):
                    reader.read_since("audio.input", end)

                handle = writer.start("stream_audio", {})
                render = driver.OutputStream.call_args.kwargs["callback"]
                handle.append([.1, .2])
                handle.append([.3, .4])
                data = np.empty((3, 1), np.float32)
                render(data, 3, None, None)
                np.testing.assert_allclose(data[:, 0], [.1, .2, .3])
                handle.flush()
                handle.append([.5])
                render(data, 3, None, None)
                np.testing.assert_allclose(data[:, 0], [.5, 0, 0])
                with self.assertRaisesRegex(RuntimeError, "buffer full"):
                    handle.append(np.zeros(48000 * 5, np.float32))
                self.assertEqual(handle.poll()["status"], "running")
                handle.cancel()
                driver.OutputStream.return_value.abort.assert_called_once()

    def test_stream_finish_waits_for_device_and_cancel_aborts_drain(self):
        sink = RobotAdapter("lamp_noodle", robot=Robot(body=None, speaker=Speaker(sample_rate=8000)))
        driver = MagicMock()
        driver.CallbackStop = StopIteration
        with patch("robot_lamp_sdk.audio.speaker._driver", return_value=driver), serving(sink) as port:
            remote, = connect("lamp_noodle", port)
            self.assertTrue(remote.describe()["operations"]["stream_audio"]["drainable"])
            with remote.open() as session:
                stream = session.start("stream_audio", {})
                callbacks = driver.OutputStream.call_args.kwargs
                stream.append([.25, -.25, .5])
                self.assertEqual(stream.poll()["available_frames"], 31997)
                stream.finish()
                with self.assertRaisesRegex(RuntimeError, "active audio stream"):
                    stream.append([.1])
                data = np.empty((2, 1), np.float32)
                callbacks["callback"](data, 2, None, None)
                self.assertEqual(stream.poll()["queued_frames"], 1)
                with self.assertRaises(StopIteration):
                    callbacks["callback"](data, 2, None, None)
                np.testing.assert_allclose(data[:, 0], [.5, 0])
                state = stream.poll()
                self.assertEqual((state["status"], state["rendered_frames"], state["available_frames"]),
                                 ("running", 3, 0))
                callbacks["finished_callback"]()
                self.assertEqual(stream.poll()["status"], "completed")
                other = session.start("stream_audio", {})
                other.append([.3])
                other.finish()
                other.cancel()
                self.assertEqual(other.poll()["status"], "cancelled")
                driver.OutputStream.return_value.abort.assert_called_once()

    def test_duplicate_routes_fail_before_opening_devices(self):
        for resource, commands, route in (("lamp.motion", ["nod"], "nod"), ("lamp.state", [], "lamp.state")):
            providers = [RobotAdapter("test", name=name, resources=[resource], capabilities=commands)
                         for name in ("first", "second")]
            with self.subTest(route=route), patch.object(Robot, "__enter__") as opened:
                with self.assertRaisesRegex(ValueError, f"Duplicate route {route} on providers first and second"):
                    with server("test", providers, 0):
                        self.fail("Ambiguous routes were accepted")
                opened.assert_not_called()

    def test_one_robot_context_for_entire_profile(self):
        name, providers = load_profile("lamp_noodle/laptop")
        robot = providers[0].robot
        with patch.object(Camera, "open") as camera, patch.object(Microphone, "open") as mic, \
                patch.object(Speaker, "open") as speaker, \
                patch.object(Robot, "__enter__", autospec=True, side_effect=Robot.__enter__) as enter:
            with server(name, providers, 0) as host:
                enter.assert_called_once_with(robot)
                handle = host.operations["nod"].start("nod", {})
                self.assertEqual(robot.state()["motion"], "nod")
                robot.execute("stop")
                self.assertEqual(handle.poll()["status"], "cancelled")
            for device in (camera, mic, speaker):
                device.assert_called_once()
                device.return_value.__exit__.assert_called_once()

    def test_failed_profile_startup_closes_camera_and_can_retry(self):
        name, providers = load_profile("lamp_noodle/laptop")
        with patch.object(Camera, "open") as camera, patch.object(Microphone, "open") as mic, \
                patch.object(Speaker, "open") as speaker:
            mic.side_effect = RuntimeError("offline")
            with self.assertRaisesRegex(RuntimeError, "offline"), server(name, providers, 0):
                self.fail("Service started despite microphone failure")
            camera.return_value.__exit__.assert_called_once()
            speaker.assert_not_called()
            mic.side_effect = None
            with server(name, providers, 0) as host:
                self.assertIn("nod", host.operations)
            self.assertEqual(camera.return_value.__exit__.call_count, 2)

    def test_large_snapshot_needs_one_request_and_no_raw_transfer(self):
        source = DepthCamera()
        pixels = np.random.default_rng(42).integers(0, 256, (480, 640, 3), dtype=np.uint8)
        source.latest_frame = Mock(return_value=(1., pixels))
        adapter = RobotAdapter("lamp_noodle", robot=Robot(body=None, camera=source), resources=["camera.rgb"])
        expected = dict(adapter.robot.capture_frame(pixels).result, timestamp=1.)
        self.assertGreater(len(expected["data_base64"]), 16384)
        with serving(adapter) as port:
            camera, = connect("lamp_noodle", port)
            with camera.open() as session, patch.object(session.connection, "request",
                                                       wraps=session.connection.request) as request:
                with self.assertRaises(ValueError):
                    session.start("capture_frame", {"frame": pixels})
                request.assert_not_called()
                result = session.start("capture_frame", {}).poll()["result"]
                request.assert_called_once_with("start", "capture_frame", [], arguments={}, array_keys=[])
                self.assertEqual(result, expected)
                source.latest_frame.assert_called_once()

    def test_unpolled_operations_are_reaped_and_receipts_bounded(self):
        from collections import OrderedDict
        handler = Handler.__new__(Handler)
        handler.running = {}
        handler.finished = OrderedDict()
        now = 0.
        with Robot(clock=lambda: now) as robot:
            for key in range(handler.receipt_limit + 10):
                handler.running[key] = robot.start("nod")
                handler.reap()
                self.assertEqual(len(handler.running), 1)
            self.assertEqual(len(handler.finished), handler.receipt_limit)
            self.assertEqual(handler.finished[key - 1]["status"], "cancelled")
            now = 10.
            handler.reap()
            self.assertFalse(handler.running)
            self.assertEqual(handler.finished[key]["status"], "completed")

    def test_parent_folder_selects_robot_independently_of_configuration(self):
        with TemporaryDirectory() as temp:
            for robot in ("lamp_noodle", "lamp_pepper"):
                root = Path(temp) / robot
                root.mkdir()
                for name in ("custom", "laptop"):
                    profile = root / (name + ".yaml")
                    profile.write_text("camera: {type: webcam, resources: [camera.rgb]}")
                    namespace, (provider,) = load_profile(profile)
                    self.assertEqual(namespace, robot)
                    self.assertEqual(provider.describe()["robot_id"], robot)
        with self.assertRaises(FileNotFoundError):
            load_profile("unknown_robot/missing")

    def test_only_top_level_capabilities_publish_operations(self):
        devices = "camera: {type: webcam, resources: [camera.rgb]}\nspeaker: {resources: [audio.output]}"
        for selection in ("", "capabilities: []\n"):
            with self.subTest(selection=selection):
                _, (provider,) = load_yaml(selection + devices)
                self.assertFalse(provider.describe()["operations"])
        with self.assertRaises(ValueError):
            load_yaml("body: {type: simulated, resources: [lamp.led], capabilities: [blink]}")

    def test_profile_discovery_does_not_open_hardware(self):
        for name, cls in [("webcam", Camera), ("realsense", RealSense)]:
            with self.subTest(name=name), patch.object(cls, "open") as opened:
                robot, (camera,) = load_yaml(f"camera: {{type: {name}, resources: [camera.rgb]}}")
                self.assertEqual(robot, "lamp_noodle")
                self.assertIsInstance(camera.robot.camera, cls)
                streams = set(camera.describe()["streams"])
                self.assertEqual(streams, {"camera.rgb"})
                opened.assert_not_called()

    def test_subset_restricts_discovery_and_access(self):
        config = "camera: {type: realsense, resources: [camera.rgbd]}"
        with patch("robot_lamp_sdk.robot.RealSense", return_value=DepthCamera()):
            _, (camera,) = load_yaml(config)
        self.assertEqual(set(camera.describe()["streams"]), {"camera.rgbd"})
        self.assertEqual(camera.describe()["operations"], {})
        with camera.open() as session:
            session.latest("camera.rgbd")
            with self.assertRaises(ValueError):
                session.latest("camera.rgb")
            with self.assertRaises(ValueError):
                session.start("capture_frame", {})
        with serving(camera) as port:
            remote, = connect("lamp_noodle", port)
            with remote.open() as session:
                session.latest("camera.rgbd")
                with self.assertRaises(ValueError):
                    session.latest("camera.pointcloud")

    def test_reject_malformed_settings(self):
        for config in ["{}", "camera: {type: fake, resources: [camera.rgb]}",
                       "speaker: {sample_rate: -1, resources: [audio.output]}",
                       "camera: {type: webcam, device: true, resources: [camera.rgb]}",
                       "microphone: {unsupported: true, resources: [audio.input]}",
                       "microphone: {resources: [audio.output]}", "speaker: {resources: [audio.input]}",
                       "camera: {type: realsense}", "speaker: {}"]:
            with self.subTest(config=config), self.assertRaises(ValueError):
                load_yaml(config)
        with self.assertRaisesRegex(ValueError, "Unknown device"):
            load_yaml("unknown: {}")
        for selection in ("[]", "[camera.unknown]", "[camera.rgb, camera.rgb]", "[camera.rgbd]",
                          "[audio.output]", "camera.rgb", "all"):
            with self.subTest(selection=selection), self.assertRaises(ValueError):
                load_yaml(f"camera: {{type: webcam, resources: {selection}}}")
        with self.assertRaisesRegex(ValueError, "robot ID"):
            load_profile("bad-id/laptop.yaml")

    def test_namespace_and_depth(self):
        adapter = RobotAdapter("lamp_noodle", robot=Robot(body=None, camera=DepthCamera(lambda: 12.5)),
                                resources=["camera.rgbd", "camera.pointcloud"])
        with serving(adapter) as port:
            with self.assertRaisesRegex(RuntimeError, "namespace mismatch"):
                connect("lamp_pepper", port)
            camera, = connect("lamp_noodle", port)
            with camera.open() as session:
                stamp, (bgr, depth) = session.latest("camera.rgbd")
                self.assertEqual(stamp, 12.5)
                self.assertEqual(bgr.shape[:2], depth.shape)
                self.assertFalse(bgr.flags.writeable)
                self.assertEqual(depth.dtype, np.float32)
                stamp, cloud = session.latest("camera.pointcloud")
                self.assertEqual(stamp, 12.5)
                self.assertEqual(cloud.shape, bgr.shape)
                np.testing.assert_array_equal(cloud, 1)

    def test_audio_round_trip_and_replacement(self):
        driver = MagicMock()
        driver.CallbackStop = StopIteration
        samples = np.array([.25, -.5], np.float32)
        def receive(**options):
            options["callback"](samples[:, None], 2, None, None)
            return MagicMock()
        driver.InputStream.side_effect = receive
        _, providers = load_yaml(
            "capabilities: [play_audio]\nmicrophone: {resources: [audio.input]}\nspeaker: {resources: [audio.output]}"
        )
        with patch.dict("sys.modules", sounddevice=driver), serving(*providers) as port:
            provider, = connect("lamp_noodle", port)
            with provider.open() as session:
                _, block = session.latest("audio.input")
                np.testing.assert_array_equal(block, samples)
            with provider.open() as output, provider.open() as other:
                args = {"samples": samples}
                handle = output.start("play_audio", args)
                self.assertEqual(handle.poll()["status"], "running")
                for invalid in ([], .2):
                    with self.assertRaises(ValueError):
                        other.start("play_audio", {"samples": invalid})
                with self.assertRaisesRegex(RuntimeError, "between"):
                    other.start("play_audio", {"samples": [2.]})
                self.assertEqual(handle.poll()["status"], "running")
                next_handle = other.start("play_audio", args)
                handle.cancel()
                handle.cancel()
                self.assertEqual(handle.poll()["status"], "cancelled")
                driver.OutputStream.return_value.abort.assert_called_once()
                self.assertEqual(next_handle.poll()["status"], "running")
                callbacks = driver.OutputStream.call_args.kwargs
                with self.assertRaises(StopIteration):
                    callbacks["callback"](np.zeros((2, 1)), 2, None, None)
                callbacks["finished_callback"]()
                self.assertEqual(next_handle.poll()["status"], "completed")

    def test_early_audio_stop_survives_background_polling_and_keeps_connection(self):
        driver = MagicMock()
        speaker = RobotAdapter("lamp_noodle", robot=Robot(body=None, speaker=True))
        with patch.dict("sys.modules", sounddevice=driver), serving(speaker) as port:
            provider, = connect("lamp_noodle", port)
            with provider.open() as output:
                handle = output.start("play_audio", {"samples": [.5]})
                driver.OutputStream.call_args.kwargs["finished_callback"]()
                other = output.start("play_audio", {"samples": [.25]})
                for _ in range(2):
                    with self.assertRaisesRegex(RuntimeError, "Speaker playback failed.*stopped"):
                        handle.poll()
                self.assertEqual(other.poll()["status"], "running")

    def test_audio_callbacks_propagate_device_errors(self):
        driver = MagicMock()
        driver.CallbackAbort = InterruptedError
        with patch.dict("sys.modules", sounddevice=driver):
            with Speaker().open() as speaker:
                handle = speaker.test_tone()
                status = MagicMock(output_underflow=True)
                status.__str__.return_value = "output underflow"
                with self.assertRaises(InterruptedError):
                    driver.OutputStream.call_args.kwargs["callback"](np.zeros((2, 1)), 2, None, status)
                with self.assertRaisesRegex(RuntimeError, "output underflow"):
                    handle.poll()
            def receive(**options):
                options["callback"](np.zeros((2, 1)), 2, None, "input overflow")
                return MagicMock()
            driver.InputStream.side_effect = receive
            with self.assertRaisesRegex(RuntimeError, "input overflow"), Microphone().open():
                self.fail("Microphone did not report capture failure")

    def test_startup_failure_releases_previous_devices(self):
        camera = RobotAdapter("lamp_noodle", robot=Robot(body=None, camera=DepthCamera()), resources=["camera.rgb"])
        microphone = Mock(sample_rate=48000, open=Mock(side_effect=RuntimeError("offline")))
        mic = RobotAdapter("lamp_noodle", name="mic", robot=Robot(body=None, microphone=microphone))
        with self.assertRaisesRegex(RuntimeError, "offline"), serving(camera, mic):
            self.fail()
        with camera.open() as session:
            self.assertIsNotNone(session.latest("camera.rgb"))

    def test_disconnect_cancels_playback(self):
        aborted = Event()
        driver = MagicMock()
        driver.OutputStream.return_value.abort.side_effect = aborted.set
        speaker = RobotAdapter("lamp_noodle", robot=Robot(body=None, speaker=True))
        with patch.dict("sys.modules", sounddevice=driver), serving(speaker) as port:
            provider, = connect("lamp_noodle", port)
            with provider.open() as output:
                output.start("play_audio", {"samples": [.5]})
            self.assertTrue(aborted.wait(2))

    def test_shutdown_closes_live_connections(self):
        with ExitStack() as clients:
            camera = RobotAdapter("lamp_noodle", robot=Robot(body=None, camera=DepthCamera()), resources=["camera.rgb"])
            with serving(camera) as port:
                provider, = connect("lamp_noodle", port)
                session = clients.enter_context(provider.open())
                session.latest("camera.rgb")
            with self.assertRaisesRegex(RuntimeError, "connection lost"):
                session.latest("camera.rgb")

    def test_profile_controls_realsense_work(self):
        for resource, rgbd, cloud in [("camera.rgb", False, False), ("camera.rgbd", True, False),
                                      ("camera.pointcloud", False, True)]:
            with self.subTest(resource=resource):
                _, (adapter,) = load_yaml(f"camera: {{type: realsense, resources: [{resource}]}}")
                self.assertEqual(set(adapter.describe()["streams"]), {resource})
                self.assertEqual(adapter.robot.camera.rgbd, rgbd)
                self.assertEqual(adapter.robot.camera.pointcloud, cloud)
        _, (camera,) = load_yaml("camera: {type: realsense, resources: [camera.rgb, camera.rgbd, camera.pointcloud]}")
        self.assertTrue(camera.robot.camera.rgbd and camera.robot.camera.pointcloud)

    def test_direct_provider_respects_disabled_outputs(self):
        source = RealSense(rgbd=False, pointcloud=False)
        camera = RobotAdapter("lamp_noodle", robot=Robot(body=None, camera=source), resources=["camera.rgb"])
        self.assertEqual(set(camera.describe()["streams"]), {"camera.rgb"})
        with self.assertRaisesRegex(ValueError, "camera.rgbd"):
            RobotAdapter("lamp_noodle", robot=Robot(body=None, camera=source), resources=["camera.rgbd"])
