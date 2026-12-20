# Building Noodle

Noodle is a robot desk lamp that expresses itself through movement and light. When it’s curious, it glances sideways, pauses, then leans in for a closer look. When it’s shy, it turns away, dims its bulb, and peeks back over its arm.

<p align="center">
  <img src="sim/robot/dummy-lamp.png" width="440" alt="Noodle, a white desk lamp with a jointed arm, casting a warm pool of light in the 3D simulator">
</p>

Control Noodle from Python and watch it move in your browser. The lamp is simulated. The webcam, microphone, and speaker come from the system running it and are optional.

Start with the [Python prompt](#quick-start) to control Noodle directly. To [add a command](docs/understanding_capabilities.md#adding-a-lamp-capability), work in the SDK. To share Noodle with the behavior controller, use the [optional lamp adapter](adapter/ADAPTER.md).

## Quick start

Install [uv](https://docs.astral.sh/uv/) and [Node.js](https://nodejs.org/) with npm. Open PowerShell in the SDK directory and install the viewer once.

```powershell
npm.cmd --prefix sim ci --ignore-scripts
```

Choose one way to launch. `uv` installs the Python dependencies on the first run.

| To use | Run |
| --- | --- |
| The lamp with your webcam, microphone, and speaker | `uv run noodle` |
| Just the simulated lamp | `uv run noodle --camera none --no-microphone --no-speaker` |

The browser shows the lamp. The terminal gives you a Python prompt with `robot` ready to use. Try these commands **one at a time** so each gesture can finish.

```python
robot.execute("curious")
robot.execute("shy")
robot.execute("nod")
```

If the browser doesn’t open, use the URL printed in the terminal. Type `exit()` at the Python prompt to quit and release the devices. Closing the tab leaves the robot running.

## Other Capabilities

### Set the light and aim it

Give Noodle a warm glow, then turn the beam 15° right and 10° down. Inspect `robot.state()` to see the current joint angles and light settings.

```python
robot.execute("set_light", {"brightness": 0.6, "color": "#ffb366"})
robot.execute("aim_light_at", {"right_deg": 15, "down_deg": 10})
robot.state()
```

### Play a dance

With a speaker enabled, try `dance_gangnam`, `dance_stayin_alive`, or `dance_uptown_funk`. Each routine moves the lamp and flashes the light in time with a [bundled recording](src/audio/assets/).

```python
dance = robot.start("dance_gangnam")
```

While it plays, try `dance.poll()` to check progress or `dance.cancel()` to stop the routine. See [Understanding capabilities](docs/understanding_capabilities.md) to list available commands, play gestures in sequence, or interrupt an action.

### Aiming and tracking

With a camera enabled, aim at the center of the preview. Use the live frame’s width and height so the target matches the camera.

```python
timestamp, bgr = robot.camera.latest_frame()
height, width = bgr.shape[:2]
robot.execute("aim_light_at", {"x": 0.5, "y": 0.5, "aspect": width / height})
```

The white ring marks the target. The glow shows where the simulated beam lands. Change `"x": 0.5` to `"x": 0.25` to aim left of center. To follow a moving bottle automatically, [serve the lamp for the behavior controller](#serve-the-laptop-profile).

### Choose and check devices

You can use `--camera none`, `--no-microphone`, and `--no-speaker` independently. Exit the prompt before relaunching with different options.

| Task | What to try |
| --- | --- |
| Choose a webcam | `uv run noodle --index 0`. On Windows, automatic selection prefers the integrated webcam and skips RealSense devices. |
| Check the microphone | Run `timestamp, samples = robot.microphone.latest_block()` and inspect `abs(samples).max()`. Read a fresh block to compare speech with silence. |
| Check the speaker | Run `robot.speaker.test_tone()` for a short tone. |
| Save a snapshot or read depth | See [Camera examples](docs/understanding_capabilities.md#camera-examples) for PNG capture and RealSense. |

## Serve the laptop profile

Use the [lamp adapter](adapter/ADAPTER.md) when the behavior controller or another Python process needs to share one running Noodle. The [laptop profile](adapter/profiles/lamp_noodle/laptop.yaml) opens the webcam, microphone and speaker on startup. You can also [start asleep](adapter/ADAPTER.md#controller-sleep-mode) or [create a profile without peripherals](adapter/ADAPTER.md#create-a-profile-without-peripherals).

Exit the Python prompt. With the controller checkout next to this one, run the service from the SDK directory. This installs the standalone transport package in the SDK environment. The controller runs separately.

```powershell
uv run --no-project --isolated --python 3.12 --with-editable . --with-editable ../behavior_controllers/behavior_adapter robot serve lamp_noodle/laptop
```

Wait for `READY`, then open the printed simulator URL. To coordinate actions such as nodding while tracking a bottle, follow the [behavior controller setup](https://github.com/Sakshee5/robot-behavior-controllers/blob/main/docs/getting-started.md). The service keeps running until you press Ctrl+C.

## For developers

- [Understanding capabilities](docs/understanding_capabilities.md) covers playback, cancellation, camera data and [adding a body gesture](docs/understanding_capabilities.md#add-a-body-gesture).
- [Lamp adapter](adapter/ADAPTER.md) explains how profiles match, which operations clients can use and how to [connect a Python client](adapter/ADAPTER.md#connect-a-python-client).
- [Adding a behavior](https://github.com/Sakshee5/robot-behavior-controllers/blob/main/docs/adding-a-behavior.md) covers deciding when to run commands or combine them into a routine.

Run the SDK and viewer tests from the repository root.

```powershell
uv run --with-editable ../behavior_controllers/behavior_adapter python -m unittest discover -s tests
node --test sim/test/beam.test.js
```
