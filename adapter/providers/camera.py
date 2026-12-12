"""Advertise only the camera streams selected by the profile."""
from ...camera import RealSense
from ...robot import Robot
from ..resources import RESOURCES
from . import Provider


class CameraAdapter(Provider):
    def __init__(self, robot_id, *, resources, robot=None, source=None):
        if robot is None:
            robot = Robot(body=None, camera=source)
        super().__init__(robot_id, robot, "camera", "camera")
        self.camera = self.device
        for name in resources:
            spec = RESOURCES.get(name)
            if spec is None or spec.device != "camera":
                raise ValueError(f"Unknown camera resource {name}")
            reader = getattr(self.camera, spec.method, None)
            if isinstance(self.camera, RealSense) and (
                (name == "camera.rgbd" and not self.camera.rgbd)
                or (name == "camera.pointcloud" and not self.camera.pointcloud)
            ):
                reader = None
            if not callable(reader):
                raise ValueError(f"Selected camera cannot provide {name}")
            self.readers[name] = reader
            self.streams[name] = {"output": spec.schema, "claims": {name: spec.access}}
        if not self.readers:
            raise ValueError("No supported camera resources")
        self.resources = list(self.streams)
        if "camera.rgb" in self.streams:
            self.operations["capture_frame"] = {"input": "empty.v1", "output": "timestamped-png.v1",
                                                "claims": self.streams["camera.rgb"]["claims"]}

    def start(self, name, arguments):
        if arguments:
            raise ValueError("capture_frame takes no arguments")
        return self.robot.capture_frame()
