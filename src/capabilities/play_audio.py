from .base import RobotCapability


class PlayAudio(RobotCapability):
    name = "play_audio"
    description = "Play mono samples at the configured speaker rate."

    def start(self, robot, arguments):
        if set(arguments) != {"samples"}:
            raise ValueError("play_audio requires samples")
        return robot.speaker.play(arguments["samples"])
