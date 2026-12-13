"""Open the simulator and a Python prompt on the same SDK robot."""
import argparse
import code
import webbrowser

from ..robot import Robot
from .dashboard import print_viewer_url, viewer


def main():
    parser = argparse.ArgumentParser(description="Open Noodle's simulator and Python prompt")
    parser.add_argument("--camera", choices=["webcam", "realsense", "none"], default="webcam")
    parser.add_argument("--index", type=int, help="Override automatic webcam selection")
    parser.add_argument("--serial", help="RealSense serial number")
    parser.add_argument("--no-microphone", action="store_true")
    parser.add_argument("--no-speaker", action="store_true")
    parser.add_argument("--no-browser", action="store_true", help="Print the URL without opening a tab")
    args = parser.parse_args()
    if args.index is not None and (args.camera != "webcam" or args.index < 0):
        parser.error("--index requires a webcam and a nonnegative index")
    if args.serial and args.camera != "realsense":
        parser.error("--serial requires --camera realsense")

    options = {}
    if args.camera == "webcam":
        options["device"] = args.index
    elif args.camera == "realsense":
        options["serial"] = args.serial
    try:
        with Robot(camera=None if args.camera == "none" else args.camera,
                   camera_options=options, microphone=not args.no_microphone,
                   speaker=not args.no_speaker) as robot, viewer(robot) as url:
            print_viewer_url(url)
            if not args.no_browser:
                webbrowser.open(url)
            code.interact(banner='Try robot.execute("nod") or robot.state(). Type exit() to close Noodle.',
                          local={"robot": robot}, exitmsg="")
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        parser.exit(1, f"FAILED {exc}\n")
