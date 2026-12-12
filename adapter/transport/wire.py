"""Local protocol: one JSON line followed by bounded, contiguous NumPy buffers."""
import json
from math import prod

import numpy as np


MAX_BYTES = 32 * 1024 * 1024
MAX_HEADER = 16384


def send(file, message, arrays=()):
    buffers = [np.ascontiguousarray(a) for a in arrays]
    if sum(a.nbytes for a in buffers) > MAX_BYTES:
        raise ValueError("Hardware message too large")
    header = dict(message, buffers=[(a.dtype.str, a.shape) for a in buffers])
    line = json.dumps(header, allow_nan=False).encode() + b"\n"
    if len(line) > MAX_HEADER:
        raise ValueError("Hardware header too large")
    file.write(line)
    for array in buffers:
        file.write(memoryview(array).cast("B"))
    file.flush()


def receive(file):
    line = file.readline(MAX_HEADER)
    if not line:
        raise EOFError("Hardware connection closed")
    if not line.endswith(b"\n"):
        raise ValueError("Invalid hardware header")
    header = json.loads(line)
    if not isinstance(header, dict) or not isinstance(header.get("buffers"), list):
        raise ValueError("Invalid hardware message")
    arrays = []
    remaining = MAX_BYTES
    for dtype, shape in header.pop("buffers"):
        if (dtype not in ("|u1", "<f4") or not 1 <= len(shape) <= 3
                or not all(type(n) is int and n > 0 for n in shape)):
            raise ValueError("Invalid hardware buffer")
        size = prod(shape) * np.dtype(dtype).itemsize
        remaining -= size
        if remaining < 0:
            raise ValueError("Hardware message too large")
        data = file.read(size)
        if len(data) != size:
            raise EOFError("Incomplete hardware buffer")
        arrays.append(np.frombuffer(data, dtype=dtype).reshape(shape))
    return header, arrays
