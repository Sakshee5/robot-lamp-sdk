# Lamp adapter

This folder connects the lamp SDK to the [behavior controller](https://github.com/Sakshee5/robot-behavior-controllers). You can [run Noodle](../README.md#quick-start) and [add SDK capabilities](../docs/understanding_capabilities.md#adding-a-lamp-capability) without either the adapter or the controller.

[Controller setup](https://github.com/Sakshee5/robot-behavior-controllers/blob/main/docs/getting-started.md) · [Inspect a profile](#inspect-a-profile) · [Choose what to publish](#choose-what-to-publish) · [Python client](#connect-a-python-client) · [Troubleshooting](#troubleshooting)

## Python environments

Keep `robot_lamp_sdk` and `behavior_controllers` side by side. Run the SDK commands below from `robot_lamp_sdk/adapter`. The first `uv run` creates `adapter/.venv` with the lamp SDK and the shared `behavior_adapter` package. Both are editable local installs. The native `uv run noodle` command still runs from the SDK root without the transport.

```powershell
uv run robot serve lamp_noodle/laptop
```

After `READY`, run `uv run behaviors serve lamp_noodle/laptop` from `behavior_controllers` in a second terminal. Open [Studio](http://127.0.0.1:8765/) or [Explorer](http://127.0.0.1:8765/explorer). While awake, the controller sends microphone audio to OpenAI.

## How the two profiles work together

Use the same `<robot>/<config>` in both repositories. For `lamp_noodle/laptop`, the folder identifies the robot and the filename identifies the configuration. Each process reads its own file.

| Profile | What it controls |
| --- | --- |
| [SDK · `adapter/profiles/lamp_noodle/laptop.yaml`](profiles/lamp_noodle/laptop.yaml) | Which devices to open, which streams clients can read and which SDK commands to publish as operations. |
| [Controller · `profiles/lamp_noodle/laptop.yaml`](https://github.com/Sakshee5/robot-behavior-controllers/blob/main/profiles/lamp_noodle/laptop.yaml) | Which behaviors to enable and when they can borrow resources or interrupt each other. |

The controller asks the adapter what the running profile offers and checks each enabled behavior’s requirements against that list. Publishing a command alone never adds a behavior to the dashboard.

For example, the SDK publishes `nod`. The controller enables [`acknowledge`](https://github.com/Sakshee5/robot-behavior-controllers/blob/main/src/behavior_controllers/behaviors/acknowledge/behavior.py), which calls `nod` three times by default. If you remove `nod` while keeping `acknowledge`, validation fails.

## Can another SDK use the same controller?

Yes. A third-party SDK can keep its native API and ship a separate adapter that implements the controller’s [adapter contract](https://github.com/Sakshee5/robot-behavior-controllers/blob/main/docs/adapter-v1.md). The adapter describes the available streams and operations, then translates requests into native SDK calls. Existing behaviors can run wherever their required names, schemas, units and resource claims match.

The shared server opens one session per client connection. [`RobotAdapter`](providers/robot.py) uses the [operation map](capabilities.py) to translate requests into SDK calls.

## Inspect a profile

From the adapter directory, run these commands without opening any devices.

```powershell
uv run robot resources
uv run robot capabilities
uv run robot check lamp_noodle/laptop
```

- `resources` lists all supported inputs and outputs, including RealSense streams.
- `capabilities` shows the operation catalog for a simulated lamp with a webcam and audio.
- `check` prints a portable manifest. In `providers[0]`, look under `streams` for data you can read and `operations` for commands you can start. The running service also publishes viewer URLs. Device availability is checked when you serve the profile.

After changing capabilities, refresh the controller's offline Explorer inventory from the adapter directory.

```powershell
uv run robot check lamp_noodle/laptop --output ../../behavior_controllers/profiles/lamp_noodle/laptop.manifest.json
```

### Inspect operation arguments

Use `from behavior_adapter import schemas` and call `schemas.parameters(operation)` on an operation descriptor. Shared inputs such as `schemas.IMAGE_POINT` use the package's definition. The lamp supplies its own `parameters` for joint targets and light settings. The native lamp SDK still validates direct Python calls independently.

## Who controls the lamp?

Each operation declares its resource needs up front so the controller can decide whether to start it. For example, find `look_at` under `operations`. Its `claims` say it reads the camera and writes to the motors, even when the light is off.

```json
{"camera.rgb": "read", "lamp.motion": "write"}
```

The controller allows shared reads and one writer per resource. While `follow_object` steers toward a bottle, `acknowledge` needs the same `lamp.motion` output to nod. The laptop profile lets the follower lend motion while detection continues. After the nods, steering resumes if the follower is still active. See [how the controller handles conflicts](https://github.com/Sakshee5/robot-behavior-controllers/blob/main/docs/lifecycle.md#concurrency-and-resource-policy).

The adapter declares resource needs before playback. The SDK plans the movement when the command starts. For example, [`shy`](../src/capabilities/shy.py) always needs motion and light. It dims the lamp to 35% of its starting brightness, then restores the original pose and brightness.

**Direct SDK and service calls bypass the controller.** They can [replace an output](../docs/understanding_capabilities.md#what-happens-when-commands-overlap) that a behavior is using.

## Create a profile without peripherals

Save this as `adapter/profiles/lamp_noodle/desk.yaml` in the SDK. It exposes the simulated lamp’s state, motion, and light while leaving the camera and audio devices closed.

```yaml
capabilities: [nod, neutral, blink, set_light]
body:
  type: simulated
  resources: [lamp.state, lamp.motion, lamp.led]
```

```powershell
uv run robot check lamp_noodle/desk
uv run robot serve lamp_noodle/desk
```

Open the printed viewer URL. A matching [controller profile](https://github.com/Sakshee5/robot-behavior-controllers/blob/main/docs/behavior-contract.md#profiles) named `lamp_noodle/desk` could enable `behaviors: [acknowledge, neutral]`. Both work with the operations above.

## Choose what to publish

Each configured device needs a nonempty `resources` list. Omit a device to leave it closed. Use the top-level `capabilities` field to control which [mapped operations](capabilities.py) clients can start.

| Setting | Effect |
| --- | --- |
| `capabilities: all` | Publish every mapped operation supported by the selected devices, resources, and calibration. |
| `capabilities: [nod, blink]` | Publish exactly these operations. Validation fails if a requirement is missing. |
| `capabilities: []` or omitted | Publish streams only. |

You can pass an explicit YAML path to `check` or `serve`. If your command is missing from the operation map, [publish the capability through the adapter](../docs/understanding_capabilities.md#publish-a-capability-through-the-adapter) first.

### Resource reference

The [resource definitions](resources.py) set the access mode. The [operation map](capabilities.py) lists which resources each command uses. For example, `nod` writes motion, `blink` writes lighting, and a dance writes both plus audio.

| Resource | Access | Data or output |
| --- | --- | --- |
| `lamp.state` | Read | Joint angles in degrees, motion, LED settings, light effect, neutral status, and aim target |
| `lamp.motion` | Write | Five-joint motion |
| `lamp.led` | Write | Brightness, color, and timed effects |
| `camera.rgb` | Read | H × W × 3 `uint8` image in OpenCV BGR order |
| `camera.rgbd` | Read | BGR image and aligned H × W `float32` depth in metres |
| `camera.pointcloud` | Read | H × W × 3 `float32` XYZ coordinates in metres on the color grid |
| `audio.input` | Read | Latest mono `float32` block, about 20 ms. Reads can skip blocks. |
| `audio.output` | Write | Mono `float32` samples in [−1, 1] at the configured sample rate |

For RealSense, set `camera.type` to `realsense`. Selecting only `camera.rgb` skips depth. RGB-D and point clouds share aligned depth from one pipeline. Use [paired reads](../docs/understanding_capabilities.md#read-realsense-depth-and-points) for synchronized color and depth.

## How the service shares one robot

At the Python prompt, your code calls [`Robot`](../src/robot.py) directly. When you [serve a profile](../README.md#serve-the-laptop-profile), the [service](service.py) owns one `Robot` and opens the devices once. The controller and other local clients share that instance through a provider named `robot`.

Both modes use the same [read-only viewer](../sim/dashboard.py). The SDK uses the [robot model](../sim/robot/) for joint limits, speeds and arm geometry even when the browser is closed. The viewer reads frames from the existing camera session.

During discovery the service returns `config` and `providers`. The provider’s `visualizations` list tells Behavior Studio which views to show. The simulator needs `lamp.state` and the preview needs `camera.rgb` or `camera.rgbd`. When both are available, they share one frame to keep the beam projection synchronized.

### Controller sleep mode

Clients discover the service with `describe` and open a session with `open` and the provider name. The service requires a provider name for `adopt_rest` and `set_rest`, even with a single provider. The shared `behavior_adapter` client handles the handshake and supplies the name from the session manifest.

Use `uv run robot serve lamp_noodle/laptop --start-asleep` to keep the camera, microphone and speaker closed until the controller wakes the lamp. The profile must publish both `droop` and `neutral` for sleep support.

When the controller requests rest, the SDK freezes playback, saves the light setting, switches the light off, closes the peripherals and hides the preview. The controller can still run `droop` and `neutral`. Other clients can read pose data but cannot move the lamp or use its sensors. If the controller disconnects, the devices stay closed until another controller takes over and wakes the lamp. Other applications can still open released hardware.

## Connect a Python client

With the [laptop service](../README.md#serve-the-laptop-profile) running and awake, open another terminal in `robot_lamp_sdk/adapter` and run `uv run python`. This example reads a timestamped PNG without starting the controller.

```python
from behavior_adapter import connect

provider, = connect("lamp_noodle", config="laptop")
with provider.open() as session:
    snapshot = session.start("capture_frame", {}).poll()["result"]
    print(snapshot["timestamp"], snapshot["mime_type"])
```

For raw pixels, call `timestamp, bgr = session.latest("camera.rgb")` inside the session. Timestamps use the same computer’s monotonic clock. The controller checks snapshot age on arrival, including encoding and transfer time.

Keep the session open while an operation runs. Disconnecting cancels that client’s remaining outputs. Each connection retains up to 128 uncollected final states. Poll long-running operations to collect their results before older handles expire.

To use an adapter in the same process, import `Robot` from `robot_lamp_sdk` and `RobotAdapter` from `robot_lamp_sdk.adapter`. For example, `RobotAdapter("lamp_noodle", robot=Robot(body=None, camera=source), resources=["camera.rgb"])` exposes a camera by itself.

### Aiming and motion

- `body.posture` publishes the neutral flag from `lamp.state` using the shared `posture.v1` schema. It shares the same read claim.
- `look_at` accepts [normalized image coordinates](../docs/understanding_capabilities.md#aim-at-a-point) and requires calibrated RGB. Use `look_at` in adapter profiles and sessions. The adapter calls the SDK’s `aim_light_at`, which also accepts angles and base coordinates when called directly.
- `greet_image` accepts the same normalized image coordinates. The adapter projects the point into the lamp’s base frame and calls the native SDK’s `greet_person` with the 3D target.
- `session.start("sway", {})` runs one motion cycle and returns to the starting pose. Cancellation freezes the pose and leaves the speaker and LED alone.
- `idle_shift` accepts an optional `duration_s` from 1 to 30 seconds for a bounded movement window.

### Continuous audio

For an ordered microphone, `session.read_since("audio.input", None)` returns a cursor at the live edge and no samples. Pass that cursor back to read all subsequent mono float32 blocks and the next cursor. Readers are independent. The driver keeps 25 blocks (about half a second). An expired cursor raises a buffer overrun. Re-establish a cursor to intentionally skip the gap.

The operations `play_audio` (one clip) and `stream_audio` (continuous playback) both write the `audio.output` resource.

Use `session.start("stream_audio", {})` once for continuous playback. The returned handle accepts `append(samples)` at the advertised sample rate, buffers up to four seconds and renders silence when empty. Call `flush()` to discard queued speech or `cancel()` to stop the stream. A new playback replaces the previous stream. These methods work through the loopback service and in-process adapter.

For a finite stream, check the operation's `drainable: true` metadata. A running handle reports `queued_frames`, `available_frames` and cumulative `rendered_frames` in `poll()`. The last count excludes inserted silence. Append no more than the available capacity, call `finish()` once at end of input, and wait for `completed` after the device drains. A temporary empty buffer keeps the stream open. Appending to a sealed stream fails. Cancellation still discards queued output immediately.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Connection refused | Wait for `READY`. The service listens on `127.0.0.1:8764`. The printed viewer URL uses another port. |
| Robot port already in use | Stop the previous service or choose a free port with `--port 8770` on the robot and `--robot-port 8770` on the controller. |
| Robot or profile mismatch | Use the same robot folder and configuration filename in both terminals. |
| A command is missing | Inspect `robot check`, then compare the profile with the [operation map](capabilities.py). Dances need motion, LEDs, and a speaker. |
| No lamp or preview in the viewer | Include `lamp.state` for the lamp and `camera.rgb` or `camera.rgbd` for the preview. |

Run the [service](service.py) on a trusted computer. The shared `behavior_adapter` transport checks robot and profile names to catch accidental mismatches. It does not authenticate local clients.
