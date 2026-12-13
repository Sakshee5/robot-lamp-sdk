"""Contract shared by every lamp command."""

from abc import ABC, abstractmethod
from enum import Enum
from typing import TYPE_CHECKING

from ..utils.validation import fields

if TYPE_CHECKING:
    from ..body.playback import Playback, PlaybackContext


class Output(str, Enum):
    MOTION = "motion"
    LIGHT = "light_effect"


class Capability(ABC):
    name: str
    description: str
    parameters = fields({})
    outputs: tuple[Output, ...]

    @abstractmethod
    def run(self, body: "PlaybackContext", arguments: dict) -> "Playback":
        """Return body.play(...) with the tracks for this invocation."""
