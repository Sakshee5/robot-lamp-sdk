# Building Noodle

Noodle is an expressive robot desk lamp you can run in a browser simulator. Ask it to nod and it dips its shade. Ask it to look shy and it folds its arm, dims the bulb, then peeks back up. The lamp moves in 3D on screen.

To take this robot from a static presence controlled by commands to dynamic presence that talks and reacts to you, serve the SDK to sibling repository [behavior_controllers](https://github.com/Sakshee5/robot-behavior-controllers)

## Running the SDK
For a new checkout, install the viewer once with
```powershell
npm.cmd --prefix sim ci --ignore-scripts
```

Python dependencies install automatically with `uv run`. Run this in `robot_lamp_sdk` to open a Python prompt and the read-only simulator.

```powershell
uv run noodle
```

The simulator shows the 3D lamp and a live camera preview. Use the Python prompt for all commands. The webcam, microphone and speaker start by default. On Windows, Noodle looks for the integrated webcam and skips RealSense devices, even when the RealSense is camera 0.

## At the Python prompt

Move your hand in front of the webcam to check the preview. Try these commands one at a time.

```python
sorted(robot.capabilities)
robot.execute("nod")
robot.execute("set_light", {"brightness": 0.6, "color": "#ffb366"})
robot.execute("aim_light_at", {"right_deg": 15, "down_deg": 10})
robot.execute("dance_gangnam")
robot.execute("stop")
robot.state()
```

The three dances play [bundled WAV clips](src/audio/assets/) through the configured speaker. Try `robot.execute("dance_stayin_alive")` or `robot.execute("dance_uptown_funk")` for the other recordings. The SDK converts the 44.1 kHz audio to the speaker rate. With `--no-speaker` the robot omits these dances. To interrupt just one dance, keep its handle and call `dance.cancel()`.

```python
dance = robot.start("dance_gangnam")
dance.poll()
dance.cancel()
```

Check the camera image size, compare microphone peaks while speaking and while quiet, and listen for a short tone.

```python
timestamp, bgr = robot.camera.latest_frame()
bgr.shape
timestamp, samples = robot.microphone.latest_block()
abs(samples).max()
robot.speaker.test_tone()
```

To check or interrupt a motion, use its playback handle. You can also aim at a normalized image point and encode the frame you just read.

```python
motion = robot.start("nod")
motion.poll()
motion.cancel()
robot.execute("aim_light_at", {"x": 0.5, "y": 0.5, "aspect": bgr.shape[1] / bgr.shape[0]})
snapshot = robot.capture_frame(bgr).result
```

### Aiming and tracking

Image aiming requires a live camera and calibration. The robot checks the supplied aspect ratio against the current frame before moving. You can use relative angles or base-frame coordinates without a camera.

Image coordinates are absolute in the unmirrored frame. The top left is `(0, 0)` and the center is `(0.5, 0.5)`. Repeating the same point during a move keeps its arrival time. Once there, the receipt reports `already_at_target=True` and `duration_s=0`. A relative command such as `{"right_deg": 15, "down_deg": 0}` turns farther on every call.

The white ring marks the requested point. The glow shows where the **simulated** beam intersects the camera's working plane, 60 cm in front of the lens by default. The glow follows the current joint angles and LED settings. It disappears when the light is off or the beam misses the frame. The overlay leaves camera pixels and captures unchanged. A real camera mount needs its own calibration.

To follow an object, send the center of its latest detection as it moves. For a bounding box in pixels on the original frame, use

```python
h, w = bgr.shape[:2]
robot.execute("aim_light_at", {"x": (left + right) / (2 * w),
                               "y": (top + bottom) / (2 * h), "aspect": w / h})
```

The controller's `follow_object` behavior handles detection, tracking and retargeting continuously. It uses the same viewer as the Python prompt.

### Checking failures

`execute()` and `start()` raise on invalid arguments, unreachable pointing targets and relative moves beyond a joint limit. Argument and target checks run before playback starts. Gestures such as dances and idle shifts vary their excursions to fit the starting pose. Joint speed limits can extend the movement time.

`execute()` returns a start receipt. Use `start()` and check `handle.poll()` for the final outcome. A later command can replace a running action, which then reports `cancelled`. Device errors raise when reading the stream or polling the affected handle. The service forwards errors as `RuntimeError`. Failed controller runs include a reason and error details when available.

Type `exit()` to release devices. Closing the browser alone leaves Python running. If the tab doesn't open, follow the URL printed in the terminal.

Use `--index N` to override webcam selection, including an explicit `--index 0`. Use `--camera none`, `--no-microphone` or `--no-speaker` to skip a device. Noodle opens the simulator even when all three devices are disabled.

## RealSense in the interactive SDK

```powershell
uv run noodle --camera realsense
```

This replaces the webcam and keeps audio enabled. Use `--serial SERIAL` to select a particular RealSense. The simulator previews color. One pipeline supplies BGR images, aligned depth in metres and XYZ points calculated on demand.

```python
timestamp, bgr = robot.camera.latest_frame()
timestamp, (bgr, depth_m) = robot.camera.latest_rgbd()
timestamp, xyz_m = robot.camera.latest_pointcloud()
```

The paired read returns synchronized color and depth. Separate calls can return different timestamps.

## Serve the laptop profile

Exit the interactive prompt before starting the service.

```powershell
uv run robot serve lamp_noodle/laptop
```

`robot serve` listens on port 8764 and prints the read-only simulator URL without opening a browser. The simulator uses a separate, automatically selected port. Open the printed URL directly or use the simulator embedded in the behavior controller dashboard. The service runs independently of the controller. Press Ctrl+C to shut it down.

The [laptop profile](adapter/profiles/lamp_noodle/laptop.yaml) publishes all [mapped robot operations](adapter/capabilities.py), lamp state, webcam RGB, microphone input and speaker output. It excludes RGB-D and point clouds.

Both launch modes start a valid command immediately. A second `nod` restarts from the current pose. A `blink` continues through a nod. New audio replaces current playback. These rules also apply across service clients. To play two complete nods, wait for the first to finish before starting the next.

Use a handle's `cancel()` to stop only the parts of that action still playing. The `stop` command freezes all motion and lighting and silences the speaker, including actions from other clients. Only the behavior controller arbitrates competing requests routed through it.

The command `uv run robot serve <folder>/<filename>` resolves to `adapter/profiles/<folder>/<filename>.yaml`. You can also pass a YAML path. Inspect the profile without opening hardware with `uv run robot check lamp_noodle/laptop`.

To read the running service from a second SDK terminal, start `uv run python`.

```python
from robot_lamp_sdk.adapter import connect
provider, = connect("lamp_noodle", config="laptop")
with provider.open() as session:
    snapshot = session.start("capture_frame", {}).poll()["result"]
    print(snapshot["timestamp"], snapshot["mime_type"])
```

The SDK encodes its latest buffered image and returns the PNG with the camera's capture timestamp. For raw pixels, use `timestamp, bgr = session.latest("camera.rgb")` inside the same session.

For object following and other coordinated behaviors, the optional [behavior controller](https://github.com/Sakshee5/robot-behavior-controllers) uses the same `lamp_noodle/laptop` name and a local YOLO26n model. From the sibling controller checkout, run `uv run --with-editable ../robot_lamp_sdk behaviors serve lamp_noodle/laptop --adapter lamp` to load this adapter for one run.

See [Adding a lamp capability](docs/architectural_decisions.md#adding-a-lamp-capability) for the file layout and playback interface, and [Architectural decisions](docs/architectural_decisions.md) for data formats and device ownership.

## Tests

```powershell
uv run python -m unittest discover -s tests
node --test sim/test/beam.test.js
```
