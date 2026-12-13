"""Instantiate the lamp's capabilities once per body."""

from copy import deepcopy

from ..utils.validation import check_schema
from .aim_light_at import AimLightAt
from .base import Capability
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


def build_registry(joints) -> dict[str, Capability]:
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
