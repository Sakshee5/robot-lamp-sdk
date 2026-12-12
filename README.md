# Hardware SDK

Use the **Python SDK** when your application owns a camera, microphone or speaker. Run the **adapter** when a behavior controller needs to share those devices under a robot ID. Both work from this checkout.

## 1. Try the SDK without hardware

Run these commands in PowerShell from the repository root with `uv` installed. The project uses Python 3.10–3.12.

```powershell
uv sync --locked
uv run --locked python -m hardware_sdk demo
```

The demo prints `Color (BGR) (240, 320, 3) uint8` and exits. It opens no physical device and starts no service.

## 2. Check a device directly

Pick a command. Each opens one device, reports a result and closes it. The speaker command plays a short tone. The camera and microphone checks print metadata without saving samples.

| Device | Command |
|---|---|
| Webcam | `uv run --locked python -m hardware_sdk webcam --index 0` |
| RealSense color only | `uv run --locked --extra realsense python -m hardware_sdk realsense` |
| RealSense with aligned depth and XYZ | `uv run --locked --extra realsense python -m hardware_sdk realsense --rgbd --pointcloud` |
| Default microphone | `uv run --locked --extra audio python -m hardware_sdk microphone` |
| Default speaker | `uv run --locked --extra audio python -m hardware_sdk speaker` |

Use `--rgbd` and `--pointcloud` independently. Add `--serial 123456789` to select a particular RealSense. Use `uv run --locked python -m hardware_sdk --help` for the command list.

### Use the Python API

Save this as `example.py` and run `uv run --locked python example.py`. Replace `DemoCamera()` with `Camera(0)` for a webcam.

```python
from hardware_sdk import Camera, DemoCamera

with DemoCamera().open() as camera:
    observed_at, bgr = camera.latest_frame()
    print(observed_at, bgr.shape)
```

For synchronized color and depth, run this example with `uv run --locked --extra realsense python example.py`.

```python
from hardware_sdk import RealSense

with RealSense(rgbd=True).open() as camera:
    observed_at, (bgr, depth_m) = camera.latest_rgbd()
    print(observed_at, bgr.shape, depth_m.shape)
```

Treat samples as read-only. Timestamps use monotonic seconds. Use the paired read when timing matters. Separate calls can observe different frames.

## 3. Run the adapter for a behavior controller

The [catalog](adapter/resources.py) lists every supported resource. The [desk profile](adapter/profiles/desk.yaml) explicitly selects all five under their respective devices. Inspect both without opening hardware.

```powershell
uv run --locked hardware resources
uv run --locked hardware check desk --robot lamp_noodle
```

### Terminal 1 in hardware_sdk

```powershell
uv run --locked --all-extras hardware serve desk --robot lamp_noodle
```

Wait for `READY lamp_noodle on 127.0.0.1:8764`. The service opens the RealSense, starts the default microphone and checks speaker settings. It opens the speaker output stream on playback. Startup fails if a required device is unavailable. Use Ctrl+C in this terminal to release the devices.

### Terminal 2 in behavior_controllers

Use the sibling controller checkout with the lamp SDK installed as described in its README. The behavior profile's parent folder must match `--robot`. Set the model path to your local YOLO26n ONNX export for physical camera tracking.

```powershell
$model = "../../robot-lamp-noodle/assets/models/yolo26n.onnx"
uv run --locked --extra vision behaviors serve profiles/lamp_noodle/tracking.yaml --hardware-port 8764 --model $model
```

Open [Lamp studio](http://127.0.0.1:8765/). Stopping the controller leaves the hardware service running. To choose a different service port, set `--port` on the adapter and the same `--hardware-port` on the controller.

### Select fewer resources

Pass a YAML path in place of `desk`. Every device needs a nonempty `resources` list. Omit unused device sections. For example, save the following as `color.yaml` to skip depth, point clouds and audio.

```yaml
camera:
  type: realsense
  resources: [camera.rgb]
```

```powershell
uv run --locked hardware check color.yaml --robot lamp_noodle
uv run --locked --extra realsense hardware serve color.yaml --robot lamp_noodle
```

For a webcam use `type: webcam` and `device: 0`. For a hardware-free service use `type: demo`. Both support `camera.rgb`. With the demo, omit the RealSense extra and start the controller with `uv run --locked behaviors serve profiles/lamp_noodle/tracking.yaml --hardware-port 8764`.

The service uses loopback on a trusted machine. A robot ID prevents accidental cross-connections. Any local process that knows the port and ID can access the exposed devices.

## Development

Read [Architectural decisions](docs/architectural_decisions.md) for the SDK boundary, adapter file map, data formats and resource selection rules. The tests use simulated devices and loopback connections.

```powershell
uv run --locked python -m unittest discover -s tests -v
```
