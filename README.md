# Hardware SDK

Open a webcam, a RealSense camera, a microphone or a speaker directly from Python. The [drivers](src/) work independently of robot IDs, profiles and behavior controllers.

## Use the SDK directly

Run scripts with `uv run --locked` and the extras needed for your devices.

```python
import time

from hardware_sdk import Camera, Microphone, RealSense, Speaker

with Camera(0).open() as webcam:
    timestamp, bgr = webcam.latest_frame()

with RealSense().open() as camera:
    timestamp, (bgr, depth_m) = camera.latest_rgbd()
    cloud_timestamp, xyz_m = camera.latest_pointcloud()

with Microphone().open() as microphone:
    timestamp, samples = microphone.latest_block()

with Speaker().open() as speaker:
    playback = speaker.play(samples)
    # Keep the context open while audio drains.
    while not playback.done:
        time.sleep(0.01)
```

## Share hardware with a behavior controller

The [adapter](adapter/) runs as a separate process. Its [resource catalog](adapter/resources.py) lists every public stream and output the SDK can expose. The [desk profile](adapter/profiles/desk.yaml) selects devices and sets `resources: all` to share every resource those devices support.

Inspect the catalog and the desk profile without starting any devices.

```powershell
uv run --locked hardware resources
uv run --locked hardware check desk --robot lamp_noodle
```

Start the service when you want to use the RealSense camera, default microphone and default speaker.

```powershell
uv run --locked --all-extras hardware serve desk --robot lamp_noodle
```

Use `desk` for the bundled profile or pass a YAML path such as `adapter/profiles/desk.yaml`. Supply the controller's robot ID with `--robot`. For example, `--robot lamp_pepper` reuses the same profile under a different namespace. In the behavior controller, any profile for that robot can request its resources using `--hardware-port 8764`. Tracking with a physical camera also needs the vision extra and a detector model.

The service opens the selected devices at startup and keeps them open until Ctrl+C. A required device that cannot open fails startup. The server binds to 127.0.0.1. The namespace prevents accidental mix-ups, but any local process that knows the port and robot ID can access the devices. Use it on a trusted machine.

### Customize a profile

To expose a subset, copy the desk file and replace `resources: all` with a list such as `resources: [camera.rgb, audio.input]`. The service skips unselected devices. An explicit resource must be supported by the configured device. The `capture_frame` operation is available only with `camera.rgb`. The shared `camera.session` claim is internal.

For a webcam, use `camera: {type: webcam, device: 0}`. For a synthetic camera, use `camera: {type: demo}`. Both expose only `camera.rgb` for video. For a specific RealSense, add a quoted `serial` under `camera`. Audio devices accept an optional `device` index or name.

## Use the service from Python

```python
from hardware_sdk.adapter import connect

providers = {p.describe()["provider"]: p for p in connect("lamp_noodle", port=8764)}
with providers["camera"].open() as session:
    timestamp, bgr = session.latest("camera.rgb")
```

| Local name | Access | Payload |
|---|---|---|
| `camera.rgb` | Shared read | H × W × 3 uint8 in OpenCV BGR order, as expected by the existing detector |
| `camera.rgbd` | Shared read | A synchronized pair of BGR and aligned float32 depth in metres from one RealSense frameset |
| `camera.pointcloud` | Shared read | H × W × 3 float32 XYZ in metres from the aligned depth frame |
| `audio.input` | Shared read | Latest 20 ms mono float32 block at the advertised sample rate |
| `audio.output` | Exclusive write | Start playback with `session.start("audio.output", {"samples": samples})`. Poll or cancel the returned handle. |

Each read returns a monotonic timestamp and a read-only sample. Two separate reads may observe different frames. Use the RGB-D pair when alignment matters. Microphone reads return the latest block and may skip blocks, so use a recording API for continuous audio. Speaker samples must be in the range −1 to 1. The local transport limits a single message to 32 MiB.

## Check changes

```powershell
uv run --locked python -m unittest discover -s tests -v
```

The tests use synthetic inputs and simulated drivers. See `docs/adapter-v1.md` in the sibling behavior_controllers repository for the provider interface. Device drivers have no controller dependency.
