from contextlib import contextmanager
from threading import Event, Lock

import numpy as np

from .driver import _driver


def test_tone_samples(sample_rate):
    t = np.arange(sample_rate // 4) / sample_rate
    return .05 * np.sin(2 * np.pi * 440 * t) * np.hanning(t.size)


class Playback:
    def __init__(self, settings, samples):
        sd = _driver()
        self.receipt = {"action": "play_audio", "duration_s": len(samples) / settings["samplerate"]}
        done = Event()
        self._done = done
        self._cancel_lock = Lock()
        self.cancelled = False
        self._error = None
        position = 0

        def render(out, frames, timing, status):
            nonlocal position
            try:
                out.fill(0)
                if status and (status.output_underflow or status.output_overflow):
                    raise RuntimeError(str(status))
                chunk = samples[position:position + frames]
                out[:len(chunk), 0] = chunk
                position += len(chunk)
            except Exception as exc:
                self._error = exc
                raise sd.CallbackAbort from exc
            if position == len(samples):
                raise sd.CallbackStop

        def finished():
            if not self.cancelled and self._error is None and position < len(samples):
                self._error = RuntimeError("Stream stopped before all samples played")
            done.set()

        self._stream = sd.OutputStream(**settings, callback=render, finished_callback=finished)
        try:
            self._stream.start()
        except BaseException:
            self._stream.close()
            raise

    @property
    def done(self):
        return self._done.is_set()

    def poll(self):
        status = "completed" if self.done else "running"
        if self._error is not None:
            raise RuntimeError(f"Speaker playback failed: {self._error}") from self._error
        return {"status": "cancelled" if self.cancelled else status, "result": {}}

    def cancel(self):
        with self._cancel_lock:
            if not self.done:
                self.cancelled = True
                self._stream.abort()
                self._done.set()

    def close(self):
        try:
            self.cancel()
        finally:
            self._stream.close()


class Speaker:
    def __init__(self, device=None, sample_rate=48000):
        self.device = device
        self.sample_rate = sample_rate
        self._open = False
        self._playback = None
        self._lock = Lock()

    def _settings(self):
        return dict(device=self.device, samplerate=self.sample_rate, channels=1, dtype="float32")

    @contextmanager
    def open(self):
        if self._open:
            raise RuntimeError("Speaker already open")
        _driver().check_output_settings(**self._settings())
        self._open = True
        try:
            yield self
        finally:
            self._open = False
            if self._playback:
                self._playback.close()
                self._playback = None

    def test_tone(self):
        """Send a quiet quarter-second tone through the selected output."""
        return self.play(test_tone_samples(self.sample_rate))

    def play(self, samples):
        with self._lock:
            return self._play(samples)

    def stop(self):
        with self._lock:
            if self._playback is not None:
                self._playback.cancel()

    def _play(self, samples):
        if not self._open:
            raise RuntimeError("Speaker is closed")
        data = np.array(samples, dtype=np.float32, copy=True)
        if data.ndim != 1 or not data.size or not np.isfinite(data).all() or np.abs(data).max() > 1:
            raise ValueError("Expected mono samples between -1 and 1")
        if self._playback:
            self._playback.close()
            self._playback = None
        self._playback = Playback(self._settings(), data)
        return self._playback
