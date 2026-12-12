"""Dispatch loopback requests to the providers opened by the service."""
from select import select
from socketserver import StreamRequestHandler, ThreadingTCPServer
from threading import Event

from .wire import receive, send


class HardwareServer(ThreadingTCPServer):
    """Disconnect clients and finish their playback cleanup before closing devices."""
    def __init__(self, robot, port):
        self.robot = robot
        self.streams = {}
        self.manifests = []
        self.output = None
        self.closing = Event()
        super().__init__(("127.0.0.1", port), Handler)

    def server_close(self):
        self.closing.set()
        super().server_close()


class Handler(StreamRequestHandler):
    wbufsize = 65536
    timeout = 3

    def handle(self):
        self.playback = None
        try:
            # Sessions can stay idle indefinitely. Bound partial reads and let
            # each worker close its own socket during shutdown on Windows.
            while not self.server.closing.is_set():
                if not select([self.request], [], [], .2)[0]:
                    continue
                request, arrays = receive(self.rfile)
                try:
                    reply, buffers = self.dispatch(request, arrays)
                except Exception as exc:
                    reply, buffers = {"error": str(exc)}, ()
                send(self.wfile, reply, buffers)
        except (OSError, EOFError, ValueError, TypeError):
            return
        finally:
            if self.playback:
                self.playback.cancel()

    def dispatch(self, request, arrays):
        if request.get("robot_id") != self.server.robot:
            raise ValueError("Hardware namespace mismatch")
        action = request["action"]
        if action == "describe":
            return {"providers": self.server.manifests}, ()
        name = request["name"]
        if action == "latest":
            stamp, payload = self.server.streams[name].latest(name)
            return {"timestamp": stamp}, payload if isinstance(payload, tuple) else (payload,)
        if name != "audio.output" or self.server.output is None:
            raise ValueError(f"Unknown operation {name}")
        if action == "start":
            if len(arrays) != 1 or arrays[0].ndim != 1 or arrays[0].dtype.str != "<f4":
                raise ValueError("Expected mono float32 audio")
            self.playback = self.server.output.start(name, {"samples": arrays[0]})
        elif action == "cancel" and self.playback:
            self.playback.cancel()
        elif action != "poll" or not self.playback:
            raise ValueError("Unknown playback request")
        return self.playback.poll(), ()
