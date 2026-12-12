"""Bind a native SDK device to the controller's provider/session interface."""
from contextlib import contextmanager


class Session:
    def __init__(self, provider):
        self.provider = provider
        self.closed = False

    def latest(self, stream):
        if self.closed or stream not in self.provider.readers:
            raise ValueError("Inactive or unknown stream")
        return self.provider.readers[stream]()

    def start(self, name, arguments):
        if self.closed or name not in self.provider.operations or not isinstance(arguments, dict):
            raise ValueError("Inactive or unknown operation")
        return self.provider.start(name, arguments)


class Provider:
    def __init__(self, robot_id, robot, component, name):
        self.robot_id = robot_id
        self.robot = robot
        self.component = component
        self.name = name
        self.device = getattr(robot, component)
        self.readers = {}
        self.streams = {}
        self.operations = {}
        self._open = False

    def describe(self):
        return {"version": 1, "robot_id": self.robot_id, "provider": self.name,
                "resources": self.resources, "streams": self.streams, "operations": self.operations}

    @contextmanager
    def bind(self):
        """Expose an already-open robot without reopening any hardware."""
        if self._open:
            raise RuntimeError(f"{self.name} already open")
        self._open = True
        session = Session(self)
        try:
            yield session
        finally:
            session.closed = True
            self._open = False

    @contextmanager
    def open(self):
        """An in-process controller can open just this provider."""
        with self.bind() as session, self.robot.open_device(self.component):
            yield session
