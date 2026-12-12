"""Optional audio backend."""
def _driver():
    try:
        import sounddevice
    except ImportError as exc:
        raise RuntimeError("Install robot-lamp-sdk[audio]") from exc
    return sounddevice
