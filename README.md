# Hardware SDK

Standalone Python camera provider for the robot adapter v1 contract. Supports a synthetic moving mug, OpenCV webcam selection and the Windows RealSense D435 RGB selector with ffmpeg. Depth and audio are outside this first release.

```powershell
uv sync --locked
uv run python -m unittest discover -s tests
```

```python
from hardware_sdk.adapter import CameraAdapter

camera = CameraAdapter("lamp_noodle")  # synthetic by default
print(camera.describe())
with camera.open() as session:
    timestamp, frame = session.latest("camera.rgb")
    handle = session.start("capture_frame", {"frame": frame})
    print(handle.poll()["result"]["mime_type"])
```

Use `device=0` for a local webcam or `device="realsense-d435"` on Windows. A session owns the capture worker. Consumers share timestamped BGR samples and treat them as read-only. The canonical adapter specification lives in the sibling behavior_controllers repository under docs/adapter-v1.md.
