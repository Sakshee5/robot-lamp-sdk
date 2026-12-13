# Architectural decisions

## Keep the SDK independent of the behavior controller

**We should be able to integrate a third-party SDK without editing its source.** We apply the same rule to our own lamp. A standalone application can operate every component through the native API, even if the adapter and controller are absent.

| Layer | Owns | Example |
|---|---|---|
| [Native SDK](../src/) | Device lifetimes, sensing, argument validation, calibration, playback and cancellation | `robot.start("nod")` moves the head within joint limits. |
| [Adapter](../adapter/) | Provider discovery, public operations and streams, schema IDs, resource names, read/write claims and translation to native calls | The adapter advertises `nod` with a write claim on `lamp.motion`. |
| [Behavior controller](https://github.com/Sakshee5/robot-behavior-controllers) | Goals, sequencing, dependency checks and arbitration between behaviors | `acknowledge` borrows motion from `follow_object`, nods three times and returns control. |

The adapter depends on the SDK. The native modules never import the adapter or controller. The controller runtime depends only on the provider contract. A deployment chooses which adapter to install and load. A behavior can run on another robot when its required operations, streams and data semantics match.

## One robot, one endpoint

A desk lamp can use a simulated body, a physical camera and laptop audio at the same time. The robot service owns these components and advertises them under one ID, such as `lamp_noodle`. A deployment selects components in [one profile](../adapter/profiles/lamp_noodle/laptop.yaml). The controller connects to a single loopback port. No driver needs its own repository, namespace or service.

The motors, LEDs, camera, microphone and speaker all belong to one [Robot](../src/robot.py). They use different native interfaces because their timing differs. The body synchronizes motion and lighting on a timeline. Camera and microphone workers supply timestamped samples. The speaker plays audio at its own sample rate. The [native registry](../src/capabilities/registry.py) exposes one `robot.capabilities` catalog. The [robot adapter](../adapter/providers/__init__.py) publishes one provider named `robot`. A single operation can read a sensor and drive several outputs.

```text
Standalone application                     Behavior controller
        │                                    │  lamp_noodle
        │                                    ▼
        │                             Adapter client
        │                                    │  loopback
        │                             Robot service
        │                                    │
        └───────────────┬────────────────────┘
                        ▼
                   SDK Robot
                        │
                        ▼
        Lamp, camera, microphone, speaker
```

## Integrating another SDK

```text
                    Behavior controller
                     Provider contract
                ┌───────────┴───────────┐
           Lamp adapter          Third-party adapter
                │                       │
            Lamp SDK             Unmodified vendor SDK
```

1. Create an adapter package alongside the vendor SDK. Implement provider discovery and sessions around the vendor's existing API. Wrap callbacks or blocking calls as needed to support polling and cancellation.
2. Map native methods to public streams and operations. Define their schemas, units and resource claims in the adapter. Discovery must describe these interfaces before any device moves.
3. Select the available devices and operations in a robot profile. Choose compatible behaviors in the controller profile.
4. Register the adapter's connector in its own package and install it in the controller environment. The controller discovers the sole installed adapter automatically. Use `--adapter lamp` to select this one when several are installed.

The lamp ships its adapter in this repository and registers it in [pyproject.toml](../pyproject.toml). A separate adapter package can register the same way with its own name and module.

```toml
[project.entry-points."behavior_controllers.adapters"]
lamp = "robot_lamp_sdk.adapter:connect"
```

The launcher calls `connect(robot_id, port, config=profile_name)` to obtain providers. A different adapter can implement this function in process or connect to its own service. No controller source change or vendor SDK patch is required.

## Standalone simulation

`uv run noodle` opens a [Python prompt](../sim/console.py) with one live `Robot`, webcam and audio. Both `noodle` and `robot serve` start the [same simulator](../sim/dashboard.py) and print its URL. The interactive prompt always asks the browser to open that URL. The service publishes the URL to local clients and never launches a browser. The read-only web server displays the lamp and sends JPEG previews from the existing camera session. The terminal owns the device lifetime.

The simulated body and the viewer use the same [robot model](../sim/robot/). The Python SDK reads joint limits, speeds and arm geometry from the URDF even when running without a viewer. Three.js is only needed to render the model in a browser. The controller embeds the running SDK viewer when the service provides its URL.

## Resources, capabilities and behaviors

A resource is something an operation can read or control. A capability is an operation the robot knows how to perform. A behavior decides when to use those operations, how to combine them and what to do when something changes.

Run `uv run robot resources` to list the [resource definitions](../adapter/resources.py) without opening devices.

- A `Stream` names a device, a method that returns `(timestamp, value)`, and the schema ID for that value. For example, `camera.rgb` reads `camera.latest_frame()` and returns an image in the `bgr8.v1` format.
- A `WriteResource` names the device a command needs to control. Several commands can share it. For example, `nod` takes no arguments and `move_joints` takes joint targets. Both require exclusive access to `lamp.motion`. Run `uv run robot capabilities` to see each command's input and output schemas.

| Resource | Controller access | Meaning |
|---|---|---|
| `lamp.motion` | Exclusive write | Five-joint pose and motion timeline |
| `lamp.led` | Exclusive write | Brightness, color and timed effects |
| `lamp.state` | Shared read | Joint angles in degrees, LED state, active tracks, neutral status and aim target |
| `camera.rgb` | Shared read | H × W × 3 uint8 in OpenCV BGR order |
| `camera.rgbd` | Shared read | One BGR image paired with aligned H × W float32 depth in metres |
| `camera.pointcloud` | Shared read | H × W × 3 float32 XYZ in metres on the color grid |
| `audio.input` | Shared read | Latest mono float32 block, about 20 ms at the declared sample rate |
| `audio.output` | Exclusive write | Mono float32 samples in [−1, 1] at the declared sample rate |

### Why playback tracks and resource claims are separate

The controller must reserve resources **before** starting an operation. The native [capability](../src/capabilities/base.py) receives the whole robot through `start(robot, arguments)`. It can call the camera, microphone, speaker or body driver. For coordinated motion and lighting the body runs a score through `body.play(motion=..., light=...)`. It never declares controller resources or repeats the track list in an `outputs` field.

The [robot operation map](../adapter/capabilities.py) names the resources each command uses. The [resource definitions](../adapter/resources.py) supply the read or write mode. The adapter publishes the resulting claims before running any command. The adapter rejects a profile that selects an operation without its required resources. The controller can then decide which operations may run together.

| Published interface | Native call | Controller claim |
|---|---|---|
| `nod` | `robot.start("nod")` | Write `lamp.motion` |
| `blink` | `robot.start("blink")` | Write `lamp.led` |
| `greet_person` | `robot.start("greet_person", {"target": point})` | Write both `lamp.motion` and `lamp.led` |
| `dance_gangnam`, `dance_stayin_alive`, `dance_uptown_funk` | `robot.start(name)` | Write `lamp.motion`, `lamp.led` and `audio.output` |
| `aim_light_at` | `robot.start("aim_light_at", image_point)` | Read `camera.rgb` and write `lamp.motion` |
| `stop` | `robot.start("stop")` | Write motion, lighting and any configured speaker |
| `capture_frame` | `robot.start("capture_frame")` | Read `camera.rgb` |
| `audio.input` | `robot.microphone.latest_block()` | Read `audio.input` |
| `audio.output` | `robot.start("play_audio", {"samples": samples})` | Write `audio.output` |

For example, the native greeting turns toward a supplied point and blinks. A behavior that finds a person, greets them and plays a spoken message would also need camera and speaker access. The controller combines the claims for the operations that behavior uses.

### Dancing with sound

The three dances use the [bundled recordings](../src/audio/assets/). Each [dance](../src/capabilities/_dance.py) loads its WAV and converts it to the configured speaker rate before starting playback. The SDK starts the body timeline immediately after starting the audio stream. The two drivers have independent clocks, so hardware latency can affect alignment.

A single handle covers motion, light and audio. It completes after all three finish. Starting a nod directly from the SDK replaces only the motion. The lighting and soundtrack continue, then the dance reports `cancelled`. Cancelling an old handle leaves newer commands alone. `robot.execute("stop")` freezes the pose and brightness and silences the speaker across clients. A controller behavior that holds the same resources must release them before another behavior can acquire them.

## Adding a lamp capability

For a device command, subclass `RobotCapability` and implement `start(robot, arguments)` as in [capture_frame.py](../src/capabilities/capture_frame.py). Register it in `robot_capabilities` when the necessary hardware is configured. A command that also needs a body score can extend `BodyCapability` and override `start` to coordinate drivers as in [the dances](../src/capabilities/_dance.py).

For a body score, start with [nod.py](../src/capabilities/nod.py) for motion or [shy.py](../src/capabilities/shy.py) for synchronized motion and light.

1. Create `src/capabilities/<command>.py` and subclass `BodyCapability`. Set `name` to the filename stem and write a description. Commands take no arguments by default. For parameters, see [set_light.py](../src/capabilities/set_light.py).
2. Implement `run(self, body, arguments)`. Read the starting pose and LED settings from `body.pose` and `body.light`. Return one `body.play(...)` call with a list of `(seconds, targets)` pairs for motion, light or both. Unspecified joints and light settings keep their previous values.
3. Import and instantiate the class in [registry.py](../src/capabilities/registry.py). Add the command to the inventory test and cover its behavior in [test_lamp.py](../tests/test_lamp.py). The native command is ready to use.
4. To expose it to the controller, add its input schema ID and required resources to `ROBOT_OPERATIONS` in [adapter/capabilities.py](../adapter/capabilities.py). Verify the advertised claims against playback in [test_adapter.py](../tests/test_adapter.py). A behavior profile can list a published command such as `nod` directly.

`robot.start("nod")` asks the lamp to validate the arguments and call `Nod.run` under the lamp lock. Keep `run` short and avoid sleeping or waiting for movement. [Playback](../src/body/playback.py) validates all tracks, applies joint speed limits and returns a separate handle for each call. Use that handle to poll or cancel the run.

## Why following stays in the controller

A mounted camera changes calibration. It does not determine which object to track or how long to wait after losing it. The controller's detector reads `camera.rgb`. The follower selects a track, checks freshness and asks the body to aim. A future onboard tracking loop could become a native capability while target selection and interruption remain controller decisions.

The native lamp accepts base-frame coordinates in metres, angular offsets or normalized image coordinates with an aspect ratio. The adapter publishes the image-point form when both RGB and calibration are available. The robot reads the latest frame and checks that the target aspect ratio matches its dimensions before moving. The frame supplies live geometry. Stored calibration supplies the camera pose, field of view and working distance. The robot does not recalibrate from each frame. Native base-frame and relative moves work without a camera. The SDK's [calibration](../src/body/aiming.py) projects image points onto a plane 0.60 m from the simulated camera. This is a desktop approximation. A different camera mount needs its own calibration. Pointing consumes motion even if brightness stays unchanged.

## Matching profiles

The [robot profile](../adapter/profiles/lamp_noodle/laptop.yaml) selects devices and their resources. Omit a device to leave it closed. Top-level `capabilities: all` publishes every mapped operation supported by the selected resources and calibration. An explicit list such as `capabilities: [nod, capture_frame, dance_gangnam]` must have all its dependencies. Use `capabilities: []` to expose streams only. Older profiles with `body.capabilities` still load.

Both repos use the parent folder as the robot ID and the filename stem as the configuration. `lamp_noodle/laptop` selects `adapter/profiles/lamp_noodle/laptop.yaml` in the SDK and `profiles/lamp_noodle/laptop.yaml` in the controller. The controller checks the robot, configuration, dependencies and schemas before opening sessions. Discovery supplies the viewer URL so the controls can embed the running simulator.

The service opens a single capture worker per camera. A color-only RealSense skips depth. RGB-D adds synchronization, alignment and metric conversion. XYZ needs aligned depth even when RGB-D is hidden, and skips the separate metric image in that case. Selecting all three shares one frameset. Each read returns a monotonic timestamp and a sample to treat as read-only. Separate reads may observe different frames. Use the paired RGB-D read for synchronization.

For `capture_frame`, the SDK reads the latest buffered image and its timestamp together. The [SDK snapshot encoder](../src/camera/snapshot.py) returns the PNG with that timestamp in one response. The controller checks freshness on receipt. Raw pixels stay in the SDK unless a client explicitly reads the camera stream. Microphone reads can skip blocks. Continuous recording would require buffering.

## File map

| File or folder | Responsibility |
|---|---|
| [src/robot.py](../src/robot.py) | Own component lifetimes and dispatch robot capabilities |
| [src/body/](../src/body/) | Pointing, speed-limited timelines and lamp execution |
| [src/camera/](../src/camera/) and [src/audio/](../src/audio/) | Physical camera and audio drivers |
| [sim/dashboard.py](../sim/dashboard.py) and [sim/camera_preview.py](../sim/camera_preview.py) | Read-only lamp view and live camera preview |
| [src/capabilities/](../src/capabilities/) | One class and file per robot command, plus the base class, registry and shared dance helpers |
| [src/utils/validation.py](../src/utils/validation.py) | Build and validate argument schemas shared by the lamp and adapter |
| [sim/robot/](../sim/robot/) | Model geometry, URDF, joint limits and mesh assets |
| [sim/viewer/](../sim/viewer/) | Three.js scene shared by the standalone viewer and controller dashboard |
| [adapter/resources.py](../adapter/resources.py) | Devices, access modes, stream readers and stream formats |
| [adapter/capabilities.py](../adapter/capabilities.py) | Map robot commands to schema IDs and required resources |
| [adapter/profile.py](../adapter/profile.py) | Bind a device selection to a namespace without opening hardware |
| [adapter/providers/](../adapter/providers/) | Describe selected streams and translate calls to SDK methods |
| [adapter/service.py](../adapter/service.py) | Enter the profile's Robot context once and serve one manifest |
| [adapter/transport/](../adapter/transport/) | Discover providers, transfer JSON and bounded NumPy buffers, track per-client operations |

Both processes share a monotonic clock on one trusted computer. The service checks the robot ID on each request. This guards against accidental cross-connections and provides no authentication. Each connection retains up to 128 uncollected final states and releases finished playback handles. Disconnecting cancels that connection's active operations. Stopping the service closes connections before releasing devices.
