"""Audio backend."""
def _driver():
    try:
        import sounddevice
    except ImportError as exc:
        raise RuntimeError("Audio driver unavailable. Run uv sync and check sounddevice.") from exc
    return sounddevice
