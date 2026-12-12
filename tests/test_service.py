import unittest
from contextlib import ExitStack, contextmanager
from pathlib import Path
from threading import Event, Thread
from unittest.mock import MagicMock, Mock, patch

import numpy as np

from robot_lamp_sdk.camera import Camera, DemoCamera, RealSense
from robot_lamp_sdk.audio import Microphone, Speaker
from robot_lamp_sdk.adapter import RESOURCES, AudioAdapter, CameraAdapter, connect, load_profile
from robot_lamp_sdk.adapter.service import server


DESK = Path(__file__).resolve().parents[1] / "adapter/profiles/desk.yaml"


def load_yaml(config):
    with patch.object(Path, "read_text", return_value=config):
        return load_profile(DESK, "lamp_noodle")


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


class DepthCamera(DemoCamera):
    def latest_rgbd(self):
        stamp, bgr = self.latest_frame()
        return stamp, (bgr, np.ones(bgr.shape[:2], np.float32))

    def latest_pointcloud(self):
        stamp, bgr = self.latest_frame()
        return stamp, np.ones(bgr.shape, np.float32)


class ServiceTests(unittest.TestCase):
    def test_desk_serves_the_full_catalog_in_either_namespace(self):
        for robot in ("lamp_noodle", "lamp_pepper"):
            with self.subTest(robot=robot), patch.object(RealSense, "open") as opened:
                namespace, providers = load_profile(DESK, robot)
                self.assertEqual(namespace, robot)
                public = set()
                for provider in providers:
                    manifest = provider.describe()
                    self.assertEqual(manifest["robot_id"], robot)
                    public.update(manifest["resources"])
                self.assertEqual(public, set(RESOURCES) | {"camera.session"})
                lamp, camera, mic, speaker = providers
                self.assertEqual(set(lamp.operations), set(lamp.lamp.capabilities) - {"stop"})
                self.assertIsInstance(camera.camera, RealSense)
                self.assertIsInstance(mic.device, Microphone)
                self.assertIsInstance(speaker.device, Speaker)
                opened.assert_not_called()

    def test_profile_discovery_does_not_open_hardware(self):
        for name, cls in [("demo", DemoCamera), ("webcam", Camera), ("realsense", RealSense)]:
            with self.subTest(name=name), patch.object(cls, "open") as opened:
                robot, (camera,) = load_yaml(f"camera: {{type: {name}, resources: [camera.rgb]}}")
                self.assertEqual(robot, "lamp_noodle")
                self.assertIsInstance(camera.camera, cls)
                streams = set(camera.describe()["streams"])
                self.assertEqual(streams, {"camera.rgb"})
                opened.assert_not_called()

    def test_subset_restricts_discovery_and_access(self):
        config = "camera: {type: realsense, resources: [camera.rgbd]}"
        with patch("robot_lamp_sdk.adapter.profile.RealSense", return_value=DepthCamera()):
            _, (camera,) = load_yaml(config)
        self.assertEqual(set(camera.describe()["streams"]), {"camera.rgbd"})
        self.assertEqual(camera.describe()["operations"], {})
        with camera.open() as session:
            session.latest("camera.rgbd")
            with self.assertRaises(ValueError):
                session.latest("camera.rgb")
            with self.assertRaises(ValueError):
                session.start("capture_frame", {"frame": None})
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
            load_profile(DESK, "lamp/noodle")

    def test_namespace_and_depth(self):
        adapter = CameraAdapter("lamp_noodle", source=DepthCamera(lambda: 12.5),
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

    def test_audio_round_trip_and_contention(self):
        driver = MagicMock()
        samples = np.array([.25, -.5], np.float32)
        def receive(**options):
            options["callback"](samples[:, None], 2, None, None)
            return MagicMock()
        driver.InputStream.side_effect = receive
        _, providers = load_yaml("microphone: {resources: [audio.input]}\nspeaker: {resources: [audio.output]}")
        with patch.dict("sys.modules", sounddevice=driver), serving(*providers) as port:
            mic, speaker = connect("lamp_noodle", port)
            with mic.open() as session:
                _, block = session.latest("audio.input")
                np.testing.assert_array_equal(block, samples)
            with speaker.open() as output, speaker.open() as other:
                args = {"samples": samples}
                handle = output.start("audio.output", args)
                self.assertEqual(handle.poll()["status"], "running")
                with self.assertRaisesRegex(RuntimeError, "busy"):
                    other.start("audio.output", args)
                handle.cancel()
                handle.cancel()
                self.assertEqual(handle.poll()["status"], "cancelled")
                driver.OutputStream.return_value.abort.assert_called_once()
                next_handle = other.start("audio.output", args)
                driver.OutputStream.call_args.kwargs["finished_callback"]()
                self.assertEqual(next_handle.poll()["status"], "completed")
                with self.assertRaisesRegex(RuntimeError, "between"):
                    output.start("audio.output", {"samples": [2.]})

    def test_startup_failure_releases_previous_devices(self):
        camera = CameraAdapter.demo("lamp_noodle")
        mic = AudioAdapter("lamp_noodle", "audio.input", Mock(open=Mock(side_effect=RuntimeError("offline"))))
        with self.assertRaisesRegex(RuntimeError, "offline"), serving(camera, mic):
            self.fail()
        with camera.open() as session:
            self.assertIsNotNone(session.latest("camera.rgb"))

    def test_disconnect_cancels_playback(self):
        aborted = Event()
        driver = MagicMock()
        driver.OutputStream.return_value.abort.side_effect = aborted.set
        speaker = AudioAdapter("lamp_noodle", "audio.output", Speaker())
        with patch.dict("sys.modules", sounddevice=driver), serving(speaker) as port:
            provider, = connect("lamp_noodle", port)
            with provider.open() as output:
                output.start("audio.output", {"samples": [.5]})
            self.assertTrue(aborted.wait(2))

    def test_shutdown_closes_live_connections(self):
        with ExitStack() as clients:
            with serving(CameraAdapter.demo("lamp_noodle")) as port:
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
                self.assertEqual(adapter.camera.rgbd, rgbd)
                self.assertEqual(adapter.camera.pointcloud, cloud)
        _, (_, camera, _, _) = load_profile(DESK, "lamp_noodle")
        self.assertTrue(camera.camera.rgbd and camera.camera.pointcloud)

    def test_direct_provider_respects_disabled_outputs(self):
        source = RealSense()
        camera = CameraAdapter("lamp_noodle", source=source, resources=["camera.rgb"])
        self.assertEqual(set(camera.describe()["streams"]), {"camera.rgb"})
        with self.assertRaisesRegex(ValueError, "camera.rgbd"):
            CameraAdapter("lamp_noodle", source=source, resources=["camera.rgbd"])
