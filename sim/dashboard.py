"""Read-only simulator for the Python prompt and the robot service."""
import json
import mimetypes
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import urlsplit

from .camera_preview import CameraPreview
from .web import viewer_asset, viewer_model


class ViewerHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def handle(self):
        # Browsers may abort an idle keep-alive connection on tab close.
        try:
            super().handle()
        except ConnectionError:
            pass

    def log_message(self, *args):
        pass

    def reply(self, data, mime="application/json", status=200):
        if mime == "application/json":
            data = json.dumps(data, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Cross-Origin-Resource-Policy", "same-site")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "frame-ancestors http://127.0.0.1:*")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
            return self.send_error(403)
        path = urlsplit(self.path).path
        try:
            if path == "/info":
                return self.reply({"lamp": bool(self.server.state), "camera": bool(self.server.preview)})
            if path == "/state" and self.server.state:
                return self.reply(self.server.state())
            if path == "/camera.jpg" and self.server.preview:
                with self.server.robot.device_lock:
                    if self.server.robot.rest_owner is not None:
                        self.server.preview.clear()
                        raise RuntimeError("Camera paused during sleep")
                    jpeg = self.server.preview.frame()
                return self.reply(jpeg, "image/jpeg")
            if path == "/model" and self.server.state:
                return self.reply(self.server.model)
            asset = viewer_asset("/sim/index.html" if path == "/" else path)
            if asset is None:
                return self.send_error(404)
            mime = "text/javascript" if asset.suffix == ".js" else mimetypes.guess_type(asset)[0]
            self.reply(asset.read_bytes(), mime or "application/octet-stream")
        except RuntimeError as exc:
            self.reply({"error": str(exc)}, status=503)
        except ConnectionError:
            pass


@contextmanager
def viewer(robot, *, streams=None):
    """Render the open robot, respecting the service profile's visible streams."""
    state = frame = None
    if robot.body is not None and (streams is None or "lamp.state" in streams):
        state = robot.state
    if robot.camera is not None:
        if streams is None or "camera.rgb" in streams:
            frame = robot.camera.latest_frame
        elif "camera.rgbd" in streams:
            frame = robot.camera.latest_rgbd
    with ThreadingHTTPServer(("127.0.0.1", 0), ViewerHandler) as server:
        server.robot = robot
        server.state = state
        if state:
            server.model = viewer_model(robot.body.calibration if frame else None)
        server.preview = robot.preview = CameraPreview(frame) if frame else None
        thread = Thread(target=server.serve_forever, args=(0.1,))
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/"
        finally:
            server.shutdown()
            thread.join()
            robot.preview = None


def print_viewer_url(url):
    if not viewer_asset("/vendor/three/build/three.module.js") or not viewer_asset("/vendor/urdf-loader/URDFLoader.js"):
        print("3D assets missing. Run npm.cmd --prefix sim ci --ignore-scripts in robot_lamp_sdk and refresh.")
    print(f"Simulator at {url}", flush=True)
