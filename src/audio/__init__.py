"""Import PortAudio only when opening a device."""
from .microphone import Microphone
from .speaker import Speaker

__all__ = ["Microphone", "Speaker"]
