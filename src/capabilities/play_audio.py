from .base import RobotCapability


class PlayAudio(RobotCapability):
    name = "play_audio"
    description = "Play mono samples at the configured speaker rate."

    def start(self, robot, arguments):
        if set(arguments) != {"samples"}:
            raise ValueError("play_audio requires samples")
        return robot.speaker.play(arguments["samples"])


class StreamAudio(RobotCapability):
    name = "stream_audio"
    description = "Start a bounded, appendable mono playback stream."

    def start(self, robot, arguments):
        if arguments:
            raise ValueError("stream_audio takes no arguments")
        return robot.speaker.stream()
