"""Contract shared by every lamp command."""

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from ..utils.validation import fields

if TYPE_CHECKING:
    from ..body.playback import Playback, PlaybackContext


class RobotCapability(ABC):
    name: str
    description: str
    parameters = fields({})

    @abstractmethod
    def start(self, robot, arguments):
        """Start this command on the robot and return its handle."""


class BodyCapability(RobotCapability):
    """A command with a motion or lighting score for the lamp driver."""

    def start(self, robot, arguments):
        return robot.body.start(self.name, arguments)

    @abstractmethod
    def run(self, body: "PlaybackContext", arguments: dict) -> "Playback":
        """Return body.play(...) with the tracks for this invocation."""
