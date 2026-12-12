"""Serve the whole robot over loopback. Each connection owns its operation handles."""
from contextlib import suppress
from select import select
from socketserver import StreamRequestHandler, ThreadingTCPServer
from threading import Event, Lock

from .wire import receive, send


class RobotServer(ThreadingTCPServer):
    def __init__(self, robot, port):
        self.robot = robot
        self.streams = {}
        self.manifests = []
        self.operations = {}
        self.command_lock = Lock()
        self.closing = Event()
        super().__init__(("127.0.0.1", port), Handler)

    def server_close(self):
        self.closing.set()
        super().server_close()


class Handler(StreamRequestHandler):
    wbufsize = 65536
    timeout = 3

    def handle(self):
        self.running = {}
        self.sequence = 0
        try:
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
            with self.server.command_lock:
                for handle in self.running.values():
                    with suppress(Exception):
                        handle.cancel()

    def dispatch(self, request, arrays):
        if request.get("robot_id") != self.server.robot:
            raise ValueError("Robot namespace mismatch")
        action = request["action"]
        if action == "describe":
            return {"providers": self.server.manifests}, ()
        name = request["name"]
        if action == "latest":
            stamp, payload = self.server.streams[name].latest(name)
            if isinstance(payload, dict):
                return {"timestamp": stamp, "state": payload}, ()
            return {"timestamp": stamp}, payload if isinstance(payload, tuple) else (payload,)
        # Claim checks, starts and cancellation must be atomic across clients.
        with self.server.command_lock:
            if action == "start":
                arguments = request["arguments"]
                if name == "audio.output":
                    if len(arrays) != 1 or arrays[0].ndim != 1 or arrays[0].dtype.str != "<f4":
                        raise ValueError("Expected mono float32 audio")
                    arguments = {"samples": arrays[0]}
                handle = self.server.operations[name].start(name, arguments)
                self.sequence += 1
                key = self.sequence
                self.running[key] = handle
            elif action in ("poll", "cancel"):
                key = request["handle"]
                handle = self.running[key]
                if action == "cancel":
                    handle.cancel()
            else:
                raise ValueError("Unknown robot command")
            state = handle.poll()
            if state["status"] != "running":
                del self.running[key]
            return {"handle": key, "state": state}, ()
