"""Serve the whole robot over loopback. Each connection owns its operation handles."""
from collections import OrderedDict
import logging
from select import select
from socketserver import StreamRequestHandler, ThreadingTCPServer
from threading import Event

from .wire import MAX_REPLY, receive, send


class RobotServer(ThreadingTCPServer):
    def __init__(self, robot, port):
        self.robot = robot
        self.config = None
        self.viewer_url = None
        self.streams = {}
        self.manifests = []
        self.operations = {}
        self.rest_session = None
        self.closing = Event()
        super().__init__(("127.0.0.1", port), Handler)

    def server_close(self):
        self.closing.set()
        super().server_close()


class Handler(StreamRequestHandler):
    wbufsize = 65536
    timeout = 3
    receipt_limit = 128

    def handle(self):
        self.owner = object()
        self.running = {}
        self.finished = OrderedDict()
        self.sequence = 0
        try:
            while not self.server.closing.is_set():
                if not select([self.request], [], [], .2)[0]:
                    self.reap()
                    continue
                request, arrays = receive(self.rfile)
                try:
                    reply, buffers = self.dispatch(request, arrays)
                except Exception as exc:
                    reply, buffers = {"error": str(exc)}, ()
                self.reap()
                send(self.wfile, reply, buffers, limit=MAX_REPLY)
        except (OSError, EOFError, ValueError, TypeError):
            return
        finally:
            for handle in self.running.values():
                try:
                    handle.cancel()
                except Exception:
                    logging.exception("Operation cleanup failed on disconnect")
            if self.server.rest_session is not None:
                self.server.rest_session.provider.robot.release_rest(self.owner)

    @staticmethod
    def poll_handle(handle):
        # A device can fail between requests. Retain the error for its owner
        # without dropping the connection or cancelling unrelated operations.
        try:
            return handle.poll()
        except Exception as exc:
            error = str(exc) or type(exc).__name__
            try:
                handle.cancel()
            except Exception as cleanup:
                error += f" (cleanup failed: {cleanup})"
            return {"status": "failed", "error": error}

    def reap(self):
        """Release native handles even if a client never polls them."""
        for key, handle in tuple(self.running.items()):
            state = self.poll_handle(handle)
            if state["status"] != "running":
                del self.running[key]
                self.finished[key] = state
                if len(self.finished) > self.receipt_limit:
                    self.finished.popitem(last=False)

    def dispatch(self, request, arrays):
        if request.get("robot_id") != self.server.robot:
            raise ValueError("Robot namespace mismatch")
        if request.get("config") is not None and request["config"] != self.server.config:
            raise ValueError(f"Profile mismatch: serving {self.server.robot}/{self.server.config}, "
                             f"requested {self.server.robot}/{request['config']}")
        action = request["action"]
        if action == "describe":
            return {"providers": self.server.manifests, "config": self.server.config,
                    "viewer_url": self.server.viewer_url}, ()
        name = request["name"]
        if action in ("adopt_rest", "set_rest"):
            session = self.server.rest_session
            # Older single-provider clients sent no provider name.
            if name is None and len(self.server.manifests) == 1:
                name = self.server.manifests[0]["provider"]
            if session is None or name != session.provider.name:
                raise ValueError("Rest control is unavailable for this provider")
            if action == "adopt_rest":
                return {"asleep": session.adopt_rest(owner=self.owner)}, ()
            session.set_rest(request["enabled"], owner=self.owner)
            return {}, ()
        if action == "read_since":
            cursor, blocks = self.server.streams[name].read_since(name, request["cursor"])
            return {"cursor": cursor}, blocks
        if action in ("append", "flush"):
            rest = self.server.rest_session
            if rest is not None and rest.provider.robot.rest_owner is not None:
                raise RuntimeError("Robot is sleeping")
            handle = self.running.get(request["handle"])
            if handle is None or not callable(getattr(handle, action, None)):
                raise ValueError("Unknown or inactive audio stream")
            if action == "append" and len(arrays) == 1 and arrays[0].dtype.str == "<f4":
                handle.append(arrays[0])
            elif action == "flush" and not arrays:
                handle.flush()
            else:
                raise ValueError("Invalid audio stream command")
            return {}, ()
        if action == "latest":
            stamp, payload = self.server.streams[name].latest(name)
            if isinstance(payload, dict):
                return {"timestamp": stamp, "state": payload}, ()
            return {"timestamp": stamp}, payload if isinstance(payload, tuple) else (payload,)
        if action == "start":
            arguments = request["arguments"]
            keys = request.get("array_keys", [])
            if (not isinstance(arguments, dict) or not isinstance(keys, list) or len(keys) != len(arrays)
                    or len(set(keys)) != len(keys) or arguments.keys() & set(keys)):
                raise ValueError("Invalid operation arguments")
            arguments.update(zip(keys, arrays))
            handle = self.server.operations[name].start(name, arguments, owner=self.owner)
            self.sequence += 1
            key = self.sequence
            self.running[key] = handle
        elif action in ("poll", "cancel"):
            key = request["handle"]
            if key in self.finished:
                return {"handle": key, "state": self.finished.pop(key)}, ()
            if key not in self.running:
                raise ValueError("Unknown or expired operation handle")
            handle = self.running[key]
            if action == "cancel":
                handle.cancel()
        else:
            raise ValueError("Unknown robot command")
        state = self.poll_handle(handle)
        if state["status"] != "running":
            del self.running[key]
        return {"handle": key, "state": state}, ()
