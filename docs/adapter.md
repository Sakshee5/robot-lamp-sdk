# Lamp adapter

Use the adapter to share one running Noodle with the behavior controller or another local Python process. For a single Python prompt, [launch Noodle directly](../README.md#quick-start).

## Inspect a profile

From the SDK directory, run these commands without opening any devices.

```powershell
uv run robot resources
uv run robot capabilities
uv run robot check lamp_noodle/laptop
```

- `resources` lists all supported inputs and outputs, including RealSense streams.
- `capabilities` shows the operation catalog for a simulated lamp with a webcam and audio.
- `check` shows exactly what the selected profile would publish. Look under `streams` for data you can read and `operations` for commands you can start. Device availability is checked when you serve the profile.

For example, find `aim_light_at` under `operations`. Its `claims` tell the controller that aiming needs the camera and motion, even when the light is off.

```json
{"camera.rgb": "read", "lamp.motion": "write"}
```

The adapter publishes only the image-point form of `aim_light_at`. It requires RGB and calibration. The [native SDK](understanding_capabilities.md#aim-at-a-point) also accepts angles and base coordinates. See [Who controls the lamp?](architectural_decisions.md#who-controls-the-lamp) for how the controller resolves competing claims.

## Connect the behavior controller

1. [Start the laptop service](../README.md#serve-the-laptop-profile) in the SDK terminal. Leave it running.
2. Open a second terminal in the sibling [behavior_controllers checkout](https://github.com/Sakshee5/robot-behavior-controllers). Its laptop profile defaults to a local YOLO26s ONNX model at `assets/models/yolo26s.onnx`. If yours is elsewhere, append `--model PATH` to the command below.
3. Set `OPENAI_API_KEY` in the controller terminal. The laptop controller starts `voice_session` when awake and streams microphone audio to OpenAI, including during speaker loans to dances and music. See [the controller setup](https://github.com/Sakshee5/robot-behavior-controllers#run-coordinated-behaviors) for details.
4. Run the controller with the lamp adapter loaded for this session.

```powershell
uv run --with-editable ../robot_lamp_sdk behaviors serve lamp_noodle/laptop --adapter lamp
```

Open [Behavior Studio](http://127.0.0.1:8765/). Place one bottle in view, select `bottle` as the target in **Follow object**, and start following. Try **Acknowledge** while the bottle remains visible. Press Ctrl+C in each terminal to shut down.

The service returns `config` and `providers` during discovery. Its first provider publishes a `visualizations` list with a URL for each view. The dashboard shows the simulator for `lamp.state` and the camera preview for `camera.rgb` or `camera.rgbd`. Either view can fill the main panel alone. With both streams, the SDK renders the scene and camera in a shared iframe to keep the beam projection synchronized. With neither, the dashboard shows controls and traces only.

### Why are there two profiles?

Both processes use `lamp_noodle/laptop`. The folder names the robot and the filename names the configuration. Each file answers a different question.

| File | What it selects |
| --- | --- |
| SDK [`adapter/profiles/lamp_noodle/laptop.yaml`](../adapter/profiles/lamp_noodle/laptop.yaml) | Devices, resources, and operations the robot offers |
| Controller [`profiles/lamp_noodle/laptop.yaml`](https://github.com/Sakshee5/robot-behavior-controllers/blob/main/profiles/lamp_noodle/laptop.yaml) | Behaviors the controller enables |

Controller profiles select explicitly registered behaviors. For example, `acknowledge` calls the SDK operation `nod` internally. To expose an operation as a standalone behavior, [declare it in the controller](https://github.com/Sakshee5/robot-behavior-controllers/blob/main/docs/adding-a-behavior.md) and enable it in the controller profile.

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

Open the printed viewer URL. To try the controller without a detector model or voice session, create `profiles/lamp_noodle/desk.yaml` in the controller checkout with `behaviors: [acknowledge, neutral]` as its contents. From that checkout, run the following command in a second terminal.

```powershell
uv run --with-editable ../robot_lamp_sdk behaviors serve lamp_noodle/desk --adapter lamp
```

Open [Behavior Studio](http://127.0.0.1:8765/) and try **Acknowledge**. Once the nods finish, select **Neutral** to return to the resting pose.

## Choose what to publish

Each configured device needs a nonempty `resources` list. Omit a device to leave it closed. Use the top-level `capabilities` field to control which [mapped operations](../adapter/capabilities.py) clients can start.

| Setting | Effect |
| --- | --- |
| `capabilities: all` | Publish every mapped operation supported by the selected devices, resources, and calibration. |
| `capabilities: [nod, blink]` | Publish exactly these operations. Validation fails if a requirement is missing. |
| `capabilities: []` or omitted | Publish streams only. |

Device resources alone never publish operations. You can pass an explicit YAML path to `check` or `serve`.

In Python, use `RobotAdapter` from `robot_lamp_sdk.adapter` for any combination of devices. For example, `RobotAdapter("lamp_noodle", robot=Robot(body=None, camera=source), resources=["camera.rgb"])` exposes a camera by itself. Import `Robot` and `Calibration` from `robot_lamp_sdk`.

### Resource reference

The [resource definitions](../adapter/resources.py) set the access mode. The [operation map](../adapter/capabilities.py) lists which resources each command uses. For example, `nod` writes motion, `blink` writes lighting, and a dance writes both plus audio.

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

For RealSense, set `camera.type` to `realsense`. Selecting only `camera.rgb` skips depth. RGB-D and point clouds share aligned depth from one pipeline. Use [paired reads](understanding_capabilities.md#read-realsense-depth-and-points) for synchronized color and depth.

## Continuous audio

For an ordered microphone, `session.read_since("audio.input", None)` returns a cursor at the live edge and no samples. Pass that cursor back to read all subsequent mono float32 blocks and the next cursor. Readers are independent. The driver keeps 25 blocks (about half a second). An expired cursor raises a buffer overrun. Re-establish a cursor to intentionally skip the gap.

Use `session.start("audio.stream", {})` once for continuous playback. The returned handle accepts `append(samples)` at the advertised sample rate, buffers up to four seconds and renders silence when empty. Call `flush()` to discard queued speech or `cancel()` to stop the stream. A new playback replaces the previous stream. These methods work through the loopback service and in-process adapter.

For a finite stream, check the operation's `drainable: true` metadata. A running handle reports `queued_frames`, `available_frames` and cumulative `rendered_frames` in `poll()`. The last count excludes inserted silence. Append no more than the available capacity, call `finish()` once at end of input, and wait for `completed` after the device drains. A temporary empty buffer keeps the stream open. Appending to a sealed stream fails. Cancellation still discards queued output immediately.

Use `session.start("sway", {})` for one motion-only cycle from the current pose. Natural completion settles at the original pose. Cancellation freezes the current pose and leaves the speaker and LED alone. The randomized idle sequence is independent.

For calibrated greetings, `greet_image` accepts the same image coordinates as `aim_light_at`. The native `greet_person` operation retains its base-frame target. `idle_shift` accepts an optional `duration_s` from 1 to 30 seconds for a bounded movement window.

## Connect a Python client

With the laptop service running, open a second SDK terminal and run `uv run python`. This example reads a timestamped PNG without starting the controller.

```python
from robot_lamp_sdk.adapter import connect

provider, = connect("lamp_noodle", config="laptop")
with provider.open() as session:
    snapshot = session.start("capture_frame", {}).poll()["result"]
    print(snapshot["timestamp"], snapshot["mime_type"])
```

For raw pixels, call `timestamp, bgr = session.latest("camera.rgb")` inside the session. Timestamps use the same computer’s monotonic clock. The controller checks snapshot age on arrival, including encoding and transfer time.

Keep the session open while an operation runs. Disconnecting cancels that client’s remaining outputs. Each connection retains up to 128 uncollected final states. Poll long-running operations to collect their results before older handles expire.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Connection refused | Wait for `READY`. The service listens on `127.0.0.1:8764`. The printed viewer URL uses another port. |
| Robot port already in use | Stop the previous service or choose a free port with `--port 8770` on the robot and `--robot-port 8770` on the controller. |
| Robot or profile mismatch | Use the same robot folder and configuration filename in both terminals. |
| A command is missing | Inspect `robot check`, then compare the profile with the [operation map](../adapter/capabilities.py). Dances need motion, LEDs, and a speaker. |
| No lamp or preview in the viewer | Include `lamp.state` for the lamp and `camera.rgb` or `camera.rgbd` for the preview. |

Run the [service](../adapter/service.py) on a trusted computer. The [transport](../adapter/transport/) checks robot and profile names to catch accidental mismatches. It does not authenticate local clients.
