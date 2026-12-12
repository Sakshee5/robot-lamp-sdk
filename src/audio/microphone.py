from contextlib import contextmanager
from threading import Event
from time import monotonic

from .driver import _driver


class Microphone:
    def __init__(self, device=None, sample_rate=48000):
        self.device = device
        self.sample_rate = sample_rate
        self._sample = None
        self._open = False

    @contextmanager
    def open(self):
        if self._open:
            raise RuntimeError("Microphone already open")
        first = Event()

        def receive(data, frames, timing, status):
            try:
                if status:
                    raise RuntimeError(str(status))
                self._sample = monotonic(), data[:, 0].copy()
            except Exception as exc:
                self._sample = exc
            first.set()

        self._open = True
        try:
            with _driver().InputStream(device=self.device, samplerate=self.sample_rate,
                                       channels=1, dtype="float32", blocksize=self.sample_rate // 50,
                                       callback=receive):
                if not first.wait(3):
                    raise RuntimeError("No microphone samples")
                self.latest_block()
                yield self
        finally:
            self._open = False
            self._sample = None

    def latest_block(self):
        sample = self._sample
        if isinstance(sample, Exception):
            raise RuntimeError(f"Microphone capture failed: {sample}") from sample
        if sample is None or monotonic() - sample[0] > 1:
            raise RuntimeError("No recent microphone samples")
        return sample
