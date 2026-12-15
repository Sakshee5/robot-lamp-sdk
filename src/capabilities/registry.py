"""Build the robot's native command catalog from its configured components."""

from copy import deepcopy

from ..utils.validation import check_schema
from .aim_light_at import AimLightAt
from .base import BodyCapability
from ._dance import Dance
from .capture_frame import CaptureFrame
from .play_audio import PlayAudio, StreamAudio
from .blink import Blink
from .curious import Curious
from .dance_gangnam import DanceGangnam
from .dance_stayin_alive import DanceStayinAlive
from .dance_uptown_funk import DanceUptownFunk
from .droop import Droop
from .excited import Excited
from .greet_person import GreetPerson
from .idle_shift import IdleShift
from .move_joints import MoveJoints
from .neutral import Neutral
from .nod import Nod
from .pulse import Pulse
from .set_light import SetLight
from .shy import Shy
from .spin import Spin
from .stand import Stand
from .stop import Stop
from .sway import Sway


def robot_capabilities(robot):
    commands = {}
    if robot.body is not None:
        for name, command in robot.body.capabilities.items():
            if isinstance(command, Dance) and robot.speaker is None:
                continue
            commands[name] = command
    if robot.camera is not None:
        commands[CaptureFrame.name] = CaptureFrame()
    if robot.speaker is not None:
        commands[PlayAudio.name] = PlayAudio()
        if callable(getattr(robot.speaker, "stream", None)):
            commands[StreamAudio.name] = StreamAudio()
    return commands


def build_registry(joints) -> dict[str, BodyCapability]:
    capabilities = (
        MoveJoints(joints),
        AimLightAt(),
        SetLight(),
        Stop(),
        GreetPerson(),
        Nod(),
        Stand(),
        Neutral(),
        Droop(),
        Spin(),
        DanceGangnam(),
        DanceUptownFunk(),
        DanceStayinAlive(),
        Excited(),
        Curious(),
        Shy(),
        IdleShift(),
        Sway(),
        Blink(),
        Pulse(),
    )
    registry = {}
    for capability in capabilities:
        if capability.name in registry:
            raise ValueError(f"Duplicate capability name: {capability.name}")
        # Keep mutable schemas local to each lamp and each command.
        capability.parameters = deepcopy(capability.parameters)
        check_schema(capability.parameters, capability.name)
        registry[capability.name] = capability
    return registry
