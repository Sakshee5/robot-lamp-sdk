import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from time import monotonic
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import numpy as np

from robot_lamp_sdk import Calibration, Robot
from robot_lamp_sdk.sim import console
from robot_lamp_sdk.sim.dashboard import viewer
from robot_lamp_sdk.camera import Camera, RealSense
from robot_lamp_sdk.audio import Microphone, Speaker
from robot_lamp_sdk.adapter import service
from robot_lamp_sdk.sim.web import viewer_asset


class SimulatorTests(unittest.TestCase):
    def test_viewer_panels_follow_published_streams(self):
        for streams, expected in [
            ([], []),
            (["lamp.state"], [("stage", "primary")]),
            (["camera.rgbd"], [("camera", "primary")]),
            (["camera.rgb", "lamp.state"], [("stage", "primary"), ("camera", "secondary")]),
        ]:
            with self.subTest(streams=streams), service.RobotServer("lamp_noodle", 0) as host:
                host.streams = dict.fromkeys(streams)
                host.manifests = [{}]
                url = "http://127.0.0.1:9000/"
                service.publish_viewer(host, url)
                views = host.manifests[0]["visualizations"]
                self.assertEqual([(v["viewport"], v["placement"]) for v in views], expected)
                self.assertTrue(all(v["url"] == url for v in views))

    def test_viewer_uses_the_active_camera_calibration(self):
        calibration = Calibration(position=(.1, -.1, .8), distance_m=.8, horizontal_fov_deg=90)
        with Robot(camera=MagicMock(), calibration=calibration) as robot, viewer(robot) as url:
            with urlopen(url + "model", timeout=3) as response:
                self.assertEqual(json.load(response)["webcam"], {
                    "position": [.1, -.1, .8], "distance": .8, "horizontal_fov_deg": 90})
        with Robot(camera=MagicMock(), calibration=None) as robot, viewer(robot) as url:
            with urlopen(url + "model", timeout=3) as response:
                self.assertNotIn("webcam", json.load(response))

    def test_launch_commands_reject_no_browser_before_loading_devices(self):
        for command, args, setup in [
            (console, ["noodle"], "Robot"),
            (service, ["robot", "serve", "lamp_noodle/laptop"], "load_profile"),
        ]:
            with self.subTest(args=args), patch("sys.argv", [*args, "--no-browser"]), \
                    patch.object(command, setup) as load, redirect_stderr(StringIO()) as error:
                with self.assertRaises(SystemExit) as exit_code:
                    command.main()
                self.assertEqual(exit_code.exception.code, 2)
                self.assertIn("--no-browser", error.getvalue())
                load.assert_not_called()

    def test_serve_publishes_viewer_without_opening_browser(self):
        def check(host):
            self.assertEqual(host.config, "laptop")
            url = host.manifests[0]["visualizations"][0]["url"]
            self.assertIn(url, output.getvalue())
            with urlopen(url + "info", timeout=3) as response:
                self.assertEqual(json.load(response), {"lamp": True, "camera": True})
            with urlopen(url + "camera.jpg", timeout=3) as response:
                self.assertEqual(response.headers["Content-Type"], "image/jpeg")

        def frame():
            return monotonic(), np.zeros((8, 8, 3), np.uint8)

        with patch("sys.argv", ["robot", "serve", "lamp_noodle/laptop", "--port", "0"]), \
                patch.object(Camera, "open") as camera, patch.object(Camera, "latest_frame", side_effect=frame), \
                patch.object(Microphone, "open"), patch.object(Speaker, "open"), \
                patch("webbrowser.open") as browser, redirect_stdout(StringIO()) as output, \
                patch.object(service.RobotServer, "serve_forever", check):
            service.main()
        browser.assert_not_called()
        camera.assert_called_once()

    def test_viewer_reads_the_same_robot_and_model(self):
        with Robot() as robot, console.viewer(robot) as url:
            with urlopen(url, timeout=3) as page:
                self.assertIn(b"/sim/dashboard.js", page.read())
            with urlopen(url + "model", timeout=3) as response:
                model = json.load(response)
            self.assertEqual(set(model["joints"]), set(robot.state()["joints_deg"]))
            with urlopen(url + model["url"].lstrip("/"), timeout=3) as response:
                self.assertIn(b"lamp_shade.stl", response.read())
            robot.execute("set_light", {"brightness": 0.42})
            with urlopen(url + "state", timeout=3) as response:
                self.assertEqual(json.load(response)["led"]["brightness"], 0.42)

    def test_viewer_only_exposes_assets(self):
        self.assertIsNone(viewer_asset("/robot/lamp_model.py"))
        self.assertIsNone(viewer_asset("/robot/../viewer/index.html"))
        self.assertTrue(viewer_asset("/robot/assets/lamp_shade.stl").is_file())

    def test_prompt_opens_printed_viewer_url_without_devices(self):
        with patch("sys.argv", ["noodle", "--camera", "none", "--no-microphone", "--no-speaker"]), \
                patch("webbrowser.open") as browser, patch.object(console.code, "interact"), \
                redirect_stdout(StringIO()) as output:
            console.main()
        browser.assert_called_once()
        self.assertIn(browser.call_args.args[0], output.getvalue())

    def test_prompt_defaults_and_realsense(self):
        for args, cls in [([], Camera), (["--camera", "realsense"], RealSense)]:
            with patch("sys.argv", ["noodle", *args]), \
                    patch.object(cls, "open") as camera, patch.object(Microphone, "open") as mic, \
                    patch.object(Speaker, "open") as speaker, patch("webbrowser.open") as browser, \
                    patch.object(console.code, "interact", side_effect=SystemExit) as prompt, \
                    redirect_stdout(StringIO()), self.assertRaises(SystemExit):
                console.main()
            browser.assert_called_once()
            for device in (camera, mic, speaker):
                device.assert_called_once()
                device.return_value.__exit__.assert_called_once()
            robot = prompt.call_args.kwargs["local"]["robot"]
            self.assertIsInstance(robot.camera, cls)
            if cls is RealSense:
                self.assertTrue(robot.camera.rgbd and robot.camera.pointcloud)
            else:
                self.assertIsNone(robot.camera.device)

    def test_viewer_honors_profile_streams(self):
        camera = MagicMock()
        with Robot(camera=camera) as robot, viewer(robot, streams={"camera.pointcloud"}) as url:
            with urlopen(url + "info", timeout=3) as response:
                self.assertEqual(json.load(response), {"lamp": False, "camera": False})
            for route in ("camera.jpg", "state", "model"):
                with self.assertRaises(HTTPError) as error:
                    urlopen(url + route, timeout=3)
                self.assertEqual(error.exception.code, 404)
            camera.latest_frame.assert_not_called()

    def test_preview_is_read_only_and_shares_capture(self):
        camera = MagicMock()
        camera.latest_frame.side_effect = lambda: (monotonic(), np.zeros((4, 4, 3), np.uint8))
        with Robot(camera=camera) as robot, viewer(robot) as url:
            with urlopen(url + "camera.jpg", timeout=3) as response:
                self.assertTrue(response.read().startswith(b"\xff\xd8"))
            camera.open.assert_called_once()
            with self.assertRaises(HTTPError) as err:
                urlopen(url + "devices", timeout=3)
            self.assertEqual(err.exception.code, 404)
            for action in ("execute", "tone", "cancel"):
                with self.assertRaises(HTTPError) as err:
                    urlopen(Request(url + action, b"{}", {"Content-Type": "application/json"}), timeout=3)
                self.assertEqual(err.exception.code, 501)
            camera.latest_frame.side_effect = RuntimeError("offline")
            with self.assertRaises(HTTPError) as err:
                urlopen(url + "camera.jpg", timeout=3)
            self.assertEqual(err.exception.code, 503)
