"""Scene description and static files shared by the SDK and controller viewers."""
from pathlib import Path

from .robot.lamp_model import LAMP_URDF, load_joints

SIM = Path(__file__).resolve().parent
_MOUNTS = {"/sim/": SIM / "viewer", "/robot/": LAMP_URDF.parent,
           "/vendor/three/": SIM / "node_modules/three",
           "/vendor/urdf-loader/": SIM / "node_modules/urdf-loader/src"}


def viewer_model(calibration=None):
    model = {"url": "/robot/" + LAMP_URDF.name,
             "view": {"position": (-0.99, 1.95, 1.02), "target": (-0.03, 0, 0.35)},
             "joints": {name: joint.urdf_name for name, joint in load_joints().items()}}
    if calibration is not None:
        model["webcam"] = {"position": calibration.position, "distance": calibration.distance_m,
                           "horizontal_fov_deg": calibration.horizontal_fov_deg}
    return model


def viewer_asset(path):
    for prefix, root in _MOUNTS.items():
        if path.startswith(prefix):
            file = (root / path[len(prefix):]).resolve()
            if (file.suffix in {".js", ".html", ".urdf", ".stl", ".png"}
                    and file.is_relative_to(root.resolve()) and file.is_file()):
                return file
    return None
