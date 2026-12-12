"""Run a one-shot device check using only the public driver API."""
import argparse
import json
from time import monotonic, sleep

import numpy as np

from . import Robot
from .camera import Camera, DemoCamera, RealSense
from .audio import Microphone, Speaker


def check_camera(args):
    if args.device == "demo":
        source = DemoCamera()
    elif args.device == "webcam":
        source = Camera(args.index)
    else:
        source = RealSense(args.serial, rgbd=args.rgbd, pointcloud=args.pointcloud)
    with source.open() as camera:
        _, frame = camera.latest_frame()
        print(f"Color (BGR) {frame.shape} {frame.dtype}")
        if args.device == "realsense" and args.rgbd:
            _, (_, depth) = camera.latest_rgbd()
            print(f"Aligned depth (m) {depth.shape} {depth.dtype}")
        if args.device == "realsense" and args.pointcloud:
            _, xyz = camera.latest_pointcloud()
            print(f"XYZ (m) {xyz.shape} {xyz.dtype}")


def check_speaker():
    with Speaker().open() as speaker:
        t = np.arange(speaker.sample_rate // 4) / speaker.sample_rate
        tone = .05 * np.sin(2 * np.pi * 440 * t) * np.hanning(t.size)
        playback = speaker.play(tone)
        deadline = monotonic() + 3
        while not playback.done:
            if monotonic() > deadline:
                raise RuntimeError("Speaker playback timed out")
            sleep(.01)
        print("Played a 250 ms test tone")


def main():
    parser = argparse.ArgumentParser(description="Check a single device, then close it")
    devices = parser.add_subparsers(dest="device", required=True)
    body = devices.add_parser('body', help='Execute a native lamp capability')
    body.add_argument('name', nargs='?', default='nod')
    body.add_argument('--arguments', type=json.loads, default={})
    devices.add_parser("demo", help="Get one synthetic frame without opening hardware")
    webcam = devices.add_parser("webcam", help="Read a webcam frame")
    webcam.add_argument("--index", type=int, default=0)
    rs = devices.add_parser("realsense", help="Read color and optional depth products")
    rs.add_argument("--serial")
    rs.add_argument("--rgbd", action="store_true")
    rs.add_argument("--pointcloud", action="store_true")
    devices.add_parser("microphone", help="Read a block from the default microphone")
    devices.add_parser("speaker", help="Play a short tone through the default speaker")
    args = parser.parse_args()
    try:
        if args.device == 'body':
            with Robot() as robot:
                receipt = robot.execute(args.name, args.arguments)
                sleep(receipt['duration_s'])
                print(json.dumps(dict(receipt=receipt, state=robot.state()), indent=2))
        elif args.device == 'microphone':
            with Microphone().open() as mic:
                _, block = mic.latest_block()
                print(f"Microphone {len(block)} samples at {mic.sample_rate} Hz")
        elif args.device == "speaker":
            check_speaker()
        else:
            check_camera(args)
    except Exception as exc:
        parser.exit(1, f"FAILED {exc}\n")


if __name__ == "__main__":
    main()
