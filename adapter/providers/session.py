"""Access one provider through a local or service-owned device session."""

from threading import Lock

from ..resources import RESOURCES


class Session:
    def __init__(self, provider):
        self.provider = provider
        self.closed = False
        self.stack = None
        self._opened = set()
        self._lock = Lock()

    def _require(self, claims):
        # The service already owns the robot. In-process callers open only
        # devices used by the streams or commands they actually request.
        if self.stack is None:
            return
        with self._lock:
            for key in claims:
                device = RESOURCES[key].device
                if device not in self._opened:
                    self.stack.enter_context(self.provider.robot.open_device(device))
                    self._opened.add(device)

    def _require_rest(self):
        if self.closed:
            raise ValueError("Inactive session")
        if not self.provider.rest_control:
            raise ValueError("Rest control is unavailable for this provider")

    def adopt_rest(self, *, owner=None):
        self._require_rest()
        return self.provider.robot.adopt_rest(owner or self)

    def set_rest(self, enabled, *, owner=None):
        self._require_rest()
        if type(enabled) is not bool:
            raise ValueError("Invalid rest mode")
        robot = self.provider.robot
        with robot.device_lock:
            robot.set_rest(enabled, owner or self, lazy=self.stack is not None)
            if enabled and self.stack is not None:
                self.stack.close()
                self._opened.clear()

    def latest(self, stream):
        if self.closed or stream not in self.provider.readers:
            raise ValueError("Inactive or unknown stream")
        with self.provider.robot.device_lock:
            if self.provider.robot.rest_owner is not None and stream not in ("lamp.state", "body.posture"):
                raise RuntimeError("Robot is sleeping")
            self._require(self.provider.streams[stream]["claims"])
            return self.provider.readers[stream]()

    def read_since(self, stream, cursor):
        if self.closed or stream not in self.provider.streams or not self.provider.streams[stream].get("ordered"):
            raise ValueError("Inactive or unordered stream")
        with self.provider.robot.device_lock:
            if self.provider.robot.rest_owner is not None:
                raise RuntimeError("Robot is sleeping")
            self._require(self.provider.streams[stream]["claims"])
            return self.provider.robot.microphone.read_since(cursor)

    def start(self, name, arguments, *, owner=None):
        if self.closed or name not in self.provider.operations or not isinstance(arguments, dict):
            raise ValueError("Inactive or unknown operation")
        with self.provider.robot.device_lock:
            sleeping = self.provider.robot.rest_owner
            if sleeping is not None and (sleeping is not (owner or self) or name not in ("droop", "neutral")):
                raise RuntimeError("Robot is sleeping")
            self._require(self.provider.operations[name]["claims"])
            return self.provider.start(name, arguments)
