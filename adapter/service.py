"""Run one local hardware namespace. Only the service owns physical devices."""
import argparse
import json
from contextlib import ExitStack, contextmanager
from dataclasses import asdict
from pathlib import Path

from .profile import load_profile
from .resources import RESOURCES
from .transport.server import HardwareServer


@contextmanager
def server(robot, providers, port):
    with ExitStack() as stack, HardwareServer(robot, port) as host:
        names = set()
        for provider in providers:
            description = provider.describe()
            if description["robot_id"] != robot:
                raise ValueError("Hardware namespace mismatch")
            if description["provider"] in names:
                raise ValueError("Duplicate hardware provider")
            names.add(description["provider"])
            session = stack.enter_context(provider.open())
            host.manifests.append(description)
            for name in description["streams"]:
                host.streams[name] = session
            if "audio.output" in description["operations"]:
                host.output = session
        yield host


def main():
    parser = argparse.ArgumentParser(description="Start devices for one local robot")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("resources", help="List supported resources without opening devices")
    for command in ("check", "serve"):
        sub = commands.add_parser(command)
        sub.add_argument("profile", type=Path, help="Path to an adapter YAML file or 'desk'")
        sub.add_argument("--robot", required=True, help="Behavior controller robot ID")
        if command == "serve":
            sub.add_argument("--port", type=int, default=8764)
    args = parser.parse_args()
    try:
        if args.command == "resources":
            print(json.dumps({name: asdict(spec) for name, spec in RESOURCES.items()}, indent=2))
            return
        path = Path(__file__).parent / "profiles/desk.yaml" if args.profile == Path("desk") else args.profile
        robot, providers = load_profile(path, args.robot)
        if args.command == "check":
            print(json.dumps([p.describe() for p in providers], indent=2))
            return
        with server(robot, providers, args.port) as host:
            print(f"READY {robot} on 127.0.0.1:{host.server_address[1]}", flush=True)
            host.serve_forever()
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        parser.exit(1, f"FAILED {exc}\n")


if __name__ == "__main__":
    main()
