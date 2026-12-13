from .base import BodyCapability


class Stop(BodyCapability):
    name = "stop"
    description = "Hold the current pose and brightness and stop speaker playback."

    def start(self, robot, arguments):
        handle = super().start(robot, arguments)
        if robot.speaker is not None:
            robot.speaker.stop()
        return handle

    def run(self, body, arguments):
        return body.play(motion=[(0, body.pose)], light=[(0, body.light)])
