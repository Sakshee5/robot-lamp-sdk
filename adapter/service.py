"""Run one local hardware namespace. Only the service owns physical devices."""
import argparse
import json
from contextlib import ExitStack, contextmanager
from dataclasses import asdict
from pathlib import Path
from select import select
from socketserver import StreamRequestHandler, ThreadingTCPServer
from threading import Event

from .profile import load_profile
from .resources import RESOURCES
from .wire import receive, send


class HardwareServer(ThreadingTCPServer):
    """Disconnect clients and finish their playback cleanup before closing devices."""
    def __init__(self, robot, port):
        self.robot = robot
        self.streams = {}
        self.manifests = []
        self.output = None
        self.closing = Event()
        super().__init__(("127.0.0.1", port), Handler)

    def server_close(self):
        self.closing.set()
        super().server_close()


class Handler(StreamRequestHandler):
    wbufsize = 65536
    timeout = 3

    def handle(self):
        self.playback = None
        try:
            # Sessions can stay idle indefinitely. Bound partial reads and let
            # each worker close its own socket during shutdown on Windows.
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
            if self.playback:
                self.playback.cancel()

    def dispatch(self, request, arrays):
        if request.get("robot_id") != self.server.robot:
            raise ValueError("Hardware namespace mismatch")
        action = request["action"]
        if action == "describe":
            return {"providers": self.server.manifests}, ()
        name = request["name"]
        if action == "latest":
            stamp, payload = self.server.streams[name].latest(name)
            return {"timestamp": stamp}, payload if isinstance(payload, tuple) else (payload,)
        if name != "audio.output" or self.server.output is None:
            raise ValueError(f"Unknown operation {name}")
        if action == "start":
            if len(arrays) != 1 or arrays[0].ndim != 1 or arrays[0].dtype.str != "<f4":
                raise ValueError("Expected mono float32 audio")
            self.playback = self.server.output.start(name, {"samples": arrays[0]})
        elif action == "cancel" and self.playback:
            self.playback.cancel()
        elif action != "poll" or not self.playback:
            raise ValueError("Unknown playback request")
        return self.playback.poll(), ()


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
