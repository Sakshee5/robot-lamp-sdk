# Robot lamp SDK

One lamp can combine a simulated five-joint body, a RealSense or webcam, a microphone and a speaker. Use the Python SDK directly, or start one local robot service for [behavior controllers](https://github.com/Sakshee5/robot-behavior-controllers).

## Try it without hardware

Use PowerShell and `uv` from the root of this repository. The SDK supports Python 3.10–3.12.

```powershell
uv sync --locked
uv run --locked python -m robot_lamp_sdk body nod
uv run --locked python -m robot_lamp_sdk demo
```

The first check plays a simulated nod and prints its receipt and final state. The second reads one synthetic camera frame. Neither starts a service.

### Use the Python API

Save this as `example.py` and run `uv run --locked python example.py`.

```python
from time import sleep
from robot_lamp_sdk import Robot

with Robot(body="simulated", camera="demo") as robot:
    robot.execute("set_light", {"brightness": 0.5})
    receipt = robot.execute("nod", {})
    timestamp, frame = robot.camera.latest_frame()
    print(frame.shape, robot.state()["motion"])
    sleep(receipt["duration_s"])
```

`execute` schedules playback and returns immediately. Leaving the context holds the current pose and closes peripherals. Use `Lamp()` for the body alone. You can pass `camera="webcam"`, `camera="realsense"`, `microphone=True` or `speaker=True` to `Robot`. Pass a configured device instance for more control.

### Check individual devices

These commands use physical devices. Choose the one you intend to open. The speaker plays a short test tone. Camera and microphone checks report sample sizes without saving the data.

| Device | Command |
|---|---|
| Webcam | `uv run --locked python -m robot_lamp_sdk webcam --index 0` |
| RealSense color | `uv run --locked --extra realsense python -m robot_lamp_sdk realsense` |
| Aligned RGB-D and point cloud | `uv run --locked --extra realsense python -m robot_lamp_sdk realsense --rgbd --pointcloud` |
| Microphone | `uv run --locked --extra audio python -m robot_lamp_sdk microphone` |
| Speaker | `uv run --locked --extra audio python -m robot_lamp_sdk speaker` |

Individual drivers work without a robot ID or controller. Use the `realsense` extra for this example.

```python
from robot_lamp_sdk.camera import RealSense

with RealSense(rgbd=True).open() as camera:
    timestamp, (bgr, depth_m) = camera.latest_rgbd()
    print(bgr.shape, depth_m.shape)
```

## Run one robot service

### 1. Inspect the available resources and capabilities

```powershell
uv run --locked robot resources
uv run --locked robot capabilities
uv run --locked robot check desk --robot lamp_noodle
```

These commands do not open devices. The [desk profile](adapter/profiles/desk.yaml) selects resources per device and allowed capabilities on the body. Claims come from the native capability catalog. For example, a nod needs motion, a blink needs lighting and a dance needs both.

### 2. Start the robot in terminal one

For a **fully simulated robot**, run the built-in demo. It exposes the lamp and a synthetic camera. The npm command prepares the optional 3D dashboard assets in this checkout.

```powershell
npm.cmd --prefix sim ci --ignore-scripts
uv run --locked robot serve demo --robot lamp_noodle
```

For the **desk setup**, run the following command instead. It opens a RealSense, starts the default microphone and checks speaker settings. The body remains simulated. The speaker opens its output stream on playback.

```powershell
uv run --locked --all-extras robot serve desk --robot lamp_noodle
```

Wait for `READY lamp_noodle on 127.0.0.1:8764`. A device failure stops startup and releases previously opened devices. The robot keeps running when a controller exits. Use Ctrl+C to stop it.

### 3. Connect from terminal two

From the sibling `behavior_controllers` checkout, run these commands for the demo.

```powershell
uv run --locked behaviors check profiles/lamp_noodle/tracking.yaml
uv run --locked behaviors serve profiles/lamp_noodle/tracking.yaml
```

Open [Lamp studio](http://127.0.0.1:8765/). With the physical desk camera, tracking needs a local detector model. Replace the model path for your machine.

```powershell
uv run --locked --extra vision behaviors serve profiles/lamp_noodle/tracking.yaml --model ../../robot-lamp-noodle/assets/models/yolo26n.onnx
```

The controller gets the robot ID from the behavior profile's parent folder. For another instance, change `--robot`, set a different `--port` on the robot and pass the matching `--robot-port` to the controller. The service uses loopback on a trusted computer. The robot ID selects a namespace and provides no authentication.

### Select a subset

Pass a path instead of `desk`. For example, save this as `tracking.yaml` to use a webcam without audio.

```yaml
body:
  type: simulated
  resources: [lamp.motion, lamp.state]
  capabilities: [nod, aim_light_at]
camera:
  type: webcam
  device: 0
  resources: [camera.rgb]
```

```powershell
uv run --locked robot check tracking.yaml --robot lamp_noodle
uv run --locked robot serve tracking.yaml --robot lamp_noodle
```

Omit unused device sections. For color-only RealSense, use `type: realsense` with `resources: [camera.rgb]`, remove `device`, and enable the `realsense` extra. The driver skips depth and point clouds. A quoted `serial` selects a particular RealSense. Audio settings accept a `device` name or index and a `sample_rate` in Hz.

## Development

Read [Architectural decisions](docs/architectural_decisions.md) for module responsibilities, control flow, data formats and the boundary between skills and behaviors.

```powershell
uv run --locked python -m unittest discover -s tests -v
node --test sim/test/beam.test.js
```

The tests use simulated devices and loopback. The Python package includes the robot model and desk profile. The optional Three.js viewer runs from the editable checkout.
