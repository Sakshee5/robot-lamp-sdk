"""Run one local robot namespace. Only the service owns physical devices."""
import argparse
import json
from contextlib import ExitStack, contextmanager
from dataclasses import asdict
from pathlib import Path

from ..sim.dashboard import print_viewer_url, viewer
from .profile import load_profile
from .resources import RESOURCES
from .providers import RobotAdapter
from ..robot import Robot
from .transport.server import RobotServer


@contextmanager
def server(robot, providers, port, *, config=None):
    with ExitStack() as stack, RobotServer(robot, port) as host:
        host.config = config
        names = set()
        robots = set()
        for provider in providers:
            description = provider.describe()
            if description["robot_id"] != robot:
                raise ValueError("Robot namespace mismatch")
            if description["provider"] in names:
                raise ValueError("Duplicate robot provider")
            names.add(description["provider"])
            # Profile providers share a single SDK robot. In-process callers can
            # also compose standalone providers that have their own devices.
            if provider.robot not in robots:
                stack.enter_context(provider.robot)
                robots.add(provider.robot)
            session = stack.enter_context(provider.bind())
            host.manifests.append(description)
            for name in description["streams"]:
                host.streams[name] = session
            for name in description["operations"]:
                host.operations[name] = session
        yield host


def main():
    parser = argparse.ArgumentParser(description="Start devices for one local robot")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("resources", help="List supported resources without opening devices")
    commands.add_parser("capabilities", help="List robot operations and their resource claims")
    for command in ("check", "serve"):
        sub = commands.add_parser(command)
        sub.add_argument("profile", type=Path,
                         help="Robot/config, e.g. lamp_noodle/laptop, or a YAML path")
        if command == "serve":
            sub.description = "Start the robot service and print the simulator URL without opening a browser."
            sub.add_argument("--port", type=int, default=8764, help="Robot service port (default: %(default)s)")
    args = parser.parse_args()
    try:
        if args.command == "resources":
            print(json.dumps({name: asdict(spec) for name, spec in RESOURCES.items()}, indent=2))
            return
        if args.command == "capabilities":
            sdk = Robot(camera="webcam", microphone=True, speaker=True)
            print(json.dumps(RobotAdapter("catalog", robot=sdk).describe()["operations"], indent=2))
            return
        robot, providers = load_profile(args.profile)
        if args.command == "check":
            print(json.dumps([p.describe() for p in providers], indent=2))
            return
        sdk = providers[0].robot
        with server(robot, providers, args.port, config=args.profile.stem) as host:
            with viewer(sdk, streams=host.streams) as url:
                host.viewer_url = url
                print(f"READY {robot}/{host.config} on 127.0.0.1:{host.server_address[1]}", flush=True)
                print_viewer_url(url)
                host.serve_forever()
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        parser.exit(1, f"FAILED {exc}\n")


if __name__ == "__main__":
    main()
