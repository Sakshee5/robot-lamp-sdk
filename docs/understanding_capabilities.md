# Understanding capabilities

A **capability** is one command Noodle can perform, such as `nod` or `capture_frame`. A **behavior** decides when to use commands. For example, the controller’s `acknowledge` behavior asks Noodle to nod three times by default, waiting for each nod to finish.

Use this guide to [sequence gestures](#play-two-gestures-in-sequence), [handle interruptions](#what-happens-when-commands-overlap), [work with the camera](#camera-examples) or [add a capability](#adding-a-lamp-capability).

## Operations and resources

The [adapter](../adapter/capabilities.py) publishes a capability as a callable **operation**. Its manifest lists each **resource** the operation reads or writes. Call the operation by name. Use the resource name to check who has control.

| Operation | Resource | Access |
|---|---|---|
| `play_audio` | `audio.output` | Write one clip |
| `stream_audio` | `audio.output` | Write a continuous stream |
| `sway` or `nod` | `lamp.motion` | Write joint motion |
| `capture_frame` | `camera.rgb` | Read a frame |

The controller decides which operations a behavior requires. For `play_music` it reserves the speaker and requests `sway` when available. A nod can take motion while the song continues. A speaker loan from `voice_session` is a separate permission in the [controller profile](../adapter/ADAPTER.md#how-the-two-profiles-work-together).

## List available commands

At the [Noodle Python prompt](../README.md#quick-start), see what your robot can do and which arguments a command accepts.

```python
sorted(robot.capabilities)
command = robot.capabilities["set_light"]
print(command.description)
print(command.parameters)
```

The list depends on the devices you enabled. For example, `capture_frame` requires a camera and dances require a speaker.

## Should I use `execute()` or `start()`?

**Both start the command immediately. Neither waits for playback to finish.** Choose based on what you need back.

| Goal | Call | Return value |
| --- | --- | --- |
| Start a gesture and move on | `robot.execute("nod")` | A receipt with the action name and planned duration |
| Check or interrupt a gesture | `robot.start("nod")` | A handle for this particular nod |
| Get a snapshot now | `robot.execute("capture_frame")` | The encoded image and its metadata |

A handle’s `poll()` returns a dictionary with `status` and `result`. Playback continues between polls. An immediate command such as `robot.start("capture_frame")` already reports `completed` on the first poll.

## Play two gestures in sequence

Two quick calls to `robot.execute("nod")` restart the motion from the current pose. To see two complete nods, wait for the first to finish. This example skips the second nod if the first was cancelled.

```python
import time

first = robot.start("nod")
while (outcome := first.poll())["status"] == "running":
    time.sleep(0.05)

if outcome["status"] == "completed":
    robot.execute("nod")
```

Joint speed limits can extend a move. Poll the handle when completion matters. Invalid arguments and unreachable targets raise errors at startup. A device failure can also raise an exception during `poll()`.

## What happens when commands overlap?

Noodle controls motion, light, and sound independently. A new command replaces only the outputs it uses. A `blink` can play during a `nod`.

Try these lines together while `shy` is still playing.

```python
shy = robot.start("shy")
nod = robot.start("nod")
shy.cancel()
print(shy.poll()["status"])  # cancelled
```

The nod takes over motion. The light would finish fading on its own, but `shy.cancel()` freezes it at its current value. The nod continues. If only part of an action is interrupted, its status stays `running` until the remaining parts finish, then becomes `cancelled`.

- Use `handle.cancel()` to stop what that action still controls. Cancelling a finished action has no effect.
- Use `robot.execute("stop")` to hold the current pose and lighting and silence the speaker. On a shared robot, **this affects every client**.

Direct commands bypass the [controller’s access rules](../adapter/ADAPTER.md#who-controls-the-lamp). The same replacement rules apply to commands from different service clients.

## Camera examples

### Save a snapshot

With a camera enabled, save a PNG in the current directory. Choose a fresh filename to avoid replacing an existing file.

```python
from base64 import b64decode
from pathlib import Path

snapshot = robot.execute("capture_frame")
Path("noodle.png").write_bytes(b64decode(snapshot["data_base64"]))
print(snapshot["timestamp"], snapshot["aspect"])
```

The timestamp records when the camera captured the frame. The [encoder](../src/camera/snapshot.py) fits the image within 640 × 480 and reports the original width-to-height ratio in `aspect`. Viewer overlays never appear in the PNG.

To encode a specific BGR array, use `robot.capture_frame(bgr).result`. A caller-supplied array has no capture timestamp.

### Aim at a point

`aim_light_at` accepts three target formats. Each row shows the entire argument dictionary.

| Target | Arguments | When to use it |
| --- | --- | --- |
| Relative angles in degrees | `{"right_deg": 15, "down_deg": 0}` | Turn from the current pose. Repeating the command turns farther, up to a joint limit. |
| Point in metres from the lamp base | `{"x": -0.72, "y": 0.18, "z": 0.77}` | Aim at a fixed location without a camera. |
| Point in an unmirrored image | `{"x": 0.5, "y": 0.5, "aspect": width / height}` | Aim at the [preview center](../README.md#aiming-and-tracking) with a calibrated camera. |

Image coordinates run from `(0, 0)` at the top left to `(1, 1)` at the bottom right. For a detection box in original image pixels, use `x = (left + right) / (2 * width)` and `y = (top + bottom) / (2 * height)`.

The SDK checks the aspect ratio against the live frame. Repeating the same image point preserves the arrival time. Once the lamp arrives, the next receipt reports `already_at_target=True` and `duration_s=0`.

The default [calibration](../src/body/aiming.py) projects points onto a plane 60 cm in front of the simulated camera. A different camera mount needs its own calibration. The glow disappears when the light is off or the beam misses the frame.

### Read RealSense depth and points

Exit the prompt and run `uv run noodle --camera realsense` in PowerShell. Add `--serial SERIAL` to select a specific device. The viewer shows color. At the new prompt, read aligned depth and 3D points in metres.

```python
timestamp, (bgr, depth_m) = robot.camera.latest_rgbd()
point_time, xyz_m = robot.camera.latest_pointcloud()
```

Use `latest_rgbd()` when color and depth must come from the same frame. Separate calls can return different timestamps. Treat the arrays as read-only.

## Adding a lamp capability

| What you want to add | Where to start |
| --- | --- |
| A gesture or light effect | [Add a body gesture](#add-a-body-gesture) using `BodyCapability`. |
| A device operation | Implement `RobotCapability.start(robot, arguments)` and return a handle, as in [`capture_frame`](../src/capabilities/capture_frame.py). Register it in [`robot_capabilities()`](../src/capabilities/registry.py) when the device is configured. |
| A gesture that also uses another device | Override `BodyCapability.start()` to coordinate the drivers, as in [`Dance`](../src/capabilities/_dance.py). |
| A rule for when to nod or what to follow | [Add a behavior](https://github.com/Sakshee5/robot-behavior-controllers/blob/main/docs/adding-a-behavior.md) in the controller. |

### Add a body gesture

1. Create `src/capabilities/<name>.py`. Subclass [`BodyCapability`](../src/capabilities/base.py), set `name` to the filename stem and write a description. Commands take no arguments by default. For a parameter schema, see [`set_light`](../src/capabilities/set_light.py).
2. Implement `run(self, body, arguments)`. Read the starting pose or light from `body.pose` or `body.light` and return a single `body.play(...)` call. Each track is a list of `(duration_in_seconds, targets)` pairs. Omitted settings retain their previous values. See [`nod`](../src/capabilities/nod.py) for motion or [`shy`](../src/capabilities/shy.py) for motion and light together.
3. Import the class in [`registry.py`](../src/capabilities/registry.py) and add an instance to `build_registry()`. Update the command inventory and test the gesture in [`test_lamp.py`](../tests/test_lamp.py).
4. Restart the [Python prompt](../README.md#quick-start) and try `robot.start("<name>")`. Use the returned handle to check completion and cancellation.

Keep `run()` short. It holds the lamp lock while the SDK validates the tracks and applies joint speed limits. Return the handle immediately so callers can poll or cancel [playback](../src/body/playback.py).

For a routine with audio, [`Dance.start()`](../src/capabilities/_dance.py) resamples the recording to the speaker rate and starts audio before the body timeline. One handle tracks all three outputs. The speaker and body use independent clocks, so device latency can affect timing.

### Publish a capability through the adapter

This step is optional. Once registered, the command works directly in Python.

1. Add the operation to [`ROBOT_OPERATIONS`](../adapter/capabilities.py). Declare its input and output schemas and every resource it reads or writes. For example, `"nod": Operation(MOTION)` uses the defaults `empty.v1` and `playback.v1`.
2. Verify that the declared claims match the outputs the command changes in [`test_adapter.py`](../tests/test_adapter.py).
3. [Choose what to publish](../adapter/ADAPTER.md#choose-what-to-publish) in the SDK profile, then [inspect the profile](../adapter/ADAPTER.md#inspect-a-profile) to confirm the operation appears.

To use it in a behavior, see [how the two profiles work together](../adapter/ADAPTER.md#how-the-two-profiles-work-together).
