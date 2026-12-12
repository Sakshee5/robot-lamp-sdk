"""Mono float32 audio. Import PortAudio only when opening a device."""
from contextlib import contextmanager
from threading import Event
from time import monotonic

import numpy as np


def _driver():
    try:
        import sounddevice
    except ImportError as exc:
        raise RuntimeError("Install hardware-sdk[audio]") from exc
    return sounddevice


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
            self._sample = monotonic(), data[:, 0].copy()
            first.set()

        self._open = True
        try:
            with _driver().InputStream(device=self.device, samplerate=self.sample_rate,
                                       channels=1, dtype="float32", blocksize=self.sample_rate // 50,
                                       callback=receive):
                if not first.wait(3):
                    raise RuntimeError("No microphone samples")
                yield self
        finally:
            self._open = False
            self._sample = None

    def latest_block(self):
        sample = self._sample
        if sample is None or monotonic() - sample[0] > 1:
            raise RuntimeError("No recent microphone samples")
        return sample


class Playback:
    def __init__(self, settings, samples):
        sd = _driver()
        done = Event()
        self._done = done
        self.cancelled = False
        position = 0

        def render(out, frames, timing, status):
            nonlocal position
            chunk = samples[position:position + frames]
            out.fill(0)
            out[:len(chunk), 0] = chunk
            position += len(chunk)
            if position == len(samples):
                raise sd.CallbackStop

        self._stream = sd.OutputStream(**settings, callback=render, finished_callback=done.set)
        try:
            self._stream.start()
        except BaseException:
            self._stream.close()
            raise

    @property
    def done(self):
        return self._done.is_set()

    def cancel(self):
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

    def play(self, samples):
        if not self._open:
            raise RuntimeError("Speaker is closed")
        data = np.array(samples, dtype=np.float32, copy=True)
        if data.ndim != 1 or not data.size or not np.isfinite(data).all() or np.abs(data).max() > 1:
            raise ValueError("Expected mono samples between -1 and 1")
        if self._playback:
            if not self._playback.done:
                raise RuntimeError("Speaker is busy")
            self._playback.close()
            self._playback = None
        self._playback = Playback(self._settings(), data)
        return self._playback
