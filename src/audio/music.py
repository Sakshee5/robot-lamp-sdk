"""Read the bundled mono PCM dance recordings at the speaker's sample rate."""
from functools import lru_cache
from importlib.resources import files
import wave

import numpy as np


@lru_cache(maxsize=6)
def soundtrack(filename, sample_rate):
    asset = files(__package__).joinpath("assets").joinpath(filename)
    with asset.open("rb") as source, wave.open(source, "rb") as wav:
        if wav.getnchannels() != 1 or wav.getsampwidth() != 2 or wav.getcomptype() != "NONE":
            raise ValueError(f"Expected mono 16-bit PCM in {filename}")
        rate, count = wav.getframerate(), wav.getnframes()
        samples = np.frombuffer(wav.readframes(count), dtype="<i2").astype(np.float32) / 32768
    if not count or len(samples) != count:
        raise ValueError(f"Incomplete recording in {filename}")
    if rate != sample_rate:
        positions = np.arange(round(count * sample_rate / rate)) * (rate / sample_rate)
        samples = np.interp(positions, np.arange(count), samples).astype(np.float32)
    samples.flags.writeable = False
    return samples
