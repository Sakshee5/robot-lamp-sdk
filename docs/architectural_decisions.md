# Architectural decisions

## One robot, one endpoint

A desk lamp can use a simulated body, a physical camera and laptop audio at the same time. The robot service owns these components and advertises them under one ID, such as `lamp_noodle`. A deployment selects components in [one profile](../adapter/profiles/lamp_noodle/laptop.yaml). The controller connects to a single loopback port. No driver needs its own repository, namespace or service.

The [native SDK](../src/) owns device operations. The [adapter](../adapter/) publishes a selection of those operations. The [behavior controller](https://github.com/Sakshee5/robot-behavior-controllers) chooses goals, coordinates work and arbitrates competing behaviors.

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

**Rule of thumb** — if you removed the adapter, could another application still use the drivers, move the body and run its gestures? It should. The native modules never import the controller or adapter. Conversely, switching from a webcam to a RealSense should leave a behavior that consumes color frames unchanged.

## Standalone simulation

`uv run noodle` opens a [Python prompt](../sim/console.py) with one live `Robot`, webcam and audio. Both `noodle` and `robot serve` start the [same simulator](../sim/dashboard.py) and print its URL. The interactive prompt always asks the browser to open that URL. The service publishes the URL to local clients and never launches a browser. The read-only web server displays the lamp and sends JPEG previews from the existing camera session. The terminal owns the device lifetime.

The simulated body and the viewer use the same [robot model](../sim/robot/). The Python SDK reads joint limits, speeds and arm geometry from the URDF even when running without a viewer. Three.js is only needed to render the model in a browser. The controller embeds the running SDK viewer when the service provides its URL.

## Resources, capabilities and behaviors

A resource is something an operation can read or control. A capability is an operation the robot knows how to perform. A behavior decides when to use those operations, how to combine them and what to do when something changes.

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

Each [capability](../src/capabilities/base.py) declares the outputs it drives. The [registry](../src/capabilities/registry.py) creates one instance per lamp. The [adapter](../adapter/capabilities.py) translates motion to `lamp.motion` and lighting to `lamp.led` for controller discovery. Profile validation checks that all required outputs exist. Only the controller uses claims to arbitrate requests.

Both SDK launch modes replace each affected output immediately. For example, starting a nod during a dance replaces its motion while the dance lighting continues. The native lamp tracks each output's current playback so an old handle can never cancel its replacement. The dance handle stays running until its remaining lighting ends, then reports `cancelled` because the motion was interrupted. The `stop` command freezes both lamp outputs across clients. Speaker playback replaces earlier audio independently.

A behavior profile can list a published skill such as `nod` directly. More complex behaviors add policy. For example, `acknowledge` borrows motion from `follow_object`, nods three times and returns control. The SDK knows how to nod. The controller decides whether a nod can interrupt another task.

## Adding a lamp capability

Start with [nod.py](../src/capabilities/nod.py) for motion or [shy.py](../src/capabilities/shy.py) for synchronized motion and light.

1. Create `src/capabilities/<command>.py` and subclass `Capability`. Set `name` to the filename stem, write a description and declare the outputs. Commands take no arguments by default. For parameters, see [set_light.py](../src/capabilities/set_light.py).
2. Implement `run(self, body, arguments)`. Read the starting pose and LED settings from `body.pose` and `body.light`. Return one `body.play(...)` call with a list of `(seconds, targets)` pairs for each declared output. Unspecified joints and light settings keep their previous values.
3. Import and instantiate the class in [registry.py](../src/capabilities/registry.py). Add the command to the inventory test and cover its behavior in [test_lamp.py](../tests/test_lamp.py). Profiles with `capabilities: all` pick it up automatically. For commands with arguments, also check the input format in [adapter/capabilities.py](../adapter/capabilities.py).

`robot.start("nod")` asks the lamp to validate the arguments and call `Nod.run` under the lamp lock. Keep `run` short and avoid sleeping or waiting for movement. [Playback](../src/body/playback.py) validates all tracks, applies joint speed limits and returns a separate handle for each call. Use that handle to poll or cancel the run.

## Why following stays in the controller

A mounted camera changes calibration. It does not determine which object to track or how long to wait after losing it. The controller's detector reads `camera.rgb`. The follower selects a track, checks freshness and asks the body to aim. A future onboard tracking loop could become a native capability while target selection and interruption remain controller decisions.

The native lamp accepts base-frame coordinates in metres, angular offsets or normalized image coordinates with an aspect ratio. The adapter publishes the image-point form for the controller. The SDK's [calibration](../src/body/aiming.py) projects image points onto a plane 0.60 m from the simulated camera. This is a desktop approximation. A different camera mount needs its own calibration. Pointing consumes motion even if brightness stays unchanged.

## Matching profiles

The [robot profile](../adapter/profiles/lamp_noodle/laptop.yaml) declares devices, their resources and permitted body capabilities. Each device must list its resources. Omit a device to leave it closed. The laptop profile follows the native lamp catalog with `capabilities: all`. Use a list of names to publish a subset, or omit `capabilities` for no body operations.

Both repos use the parent folder as the robot ID and the filename stem as the configuration. `lamp_noodle/laptop` selects `adapter/profiles/lamp_noodle/laptop.yaml` in the SDK and `profiles/lamp_noodle/laptop.yaml` in the controller. The controller checks the robot, configuration, dependencies and schemas before opening sessions. Discovery supplies the viewer URL so the controls can embed the running simulator.

The service opens a single capture worker per camera. A color-only RealSense skips depth. RGB-D adds synchronization, alignment and metric conversion. XYZ needs aligned depth even when RGB-D is hidden, and skips the separate metric image in that case. Selecting all three shares one frameset. Each read returns a monotonic timestamp and a sample to treat as read-only. Separate reads may observe different frames. Use the paired RGB-D read for synchronization.

For `capture_frame`, the SDK reads the latest buffered image and its timestamp together. The [SDK snapshot encoder](../src/camera/snapshot.py) returns the PNG with that timestamp in one response. The controller checks freshness on receipt. Raw pixels stay in the SDK unless a client explicitly reads the camera stream. Microphone reads can skip blocks. Continuous recording would require buffering.

## File map

| File or folder | Responsibility |
|---|---|
| [src/robot.py](../src/robot.py) | Own the body and peripheral lifetimes for both launch modes |
| [src/body/](../src/body/) | Pointing, speed-limited timelines and lamp execution |
| [src/camera/](../src/camera/) and [src/audio/](../src/audio/) | Physical camera and audio drivers |
| [sim/dashboard.py](../sim/dashboard.py) and [sim/camera_preview.py](../sim/camera_preview.py) | Read-only lamp view and live camera preview |
| [src/capabilities/](../src/capabilities/) | One class and file per lamp command, plus the base class, registry and shared dance helpers |
| [src/utils/validation.py](../src/utils/validation.py) | Build and validate argument schemas shared by the lamp and adapter |
| [sim/robot/](../sim/robot/) | Model geometry, URDF, joint limits and mesh assets |
| [sim/viewer/](../sim/viewer/) | Three.js scene shared by the standalone viewer and controller dashboard |
| [adapter/resources.py](../adapter/resources.py) | Public resource names, data formats and access modes |
| [adapter/profile.py](../adapter/profile.py) | Bind a device selection to a namespace without opening hardware |
| [adapter/providers/](../adapter/providers/) | Describe selected streams and translate calls to SDK methods |
| [adapter/service.py](../adapter/service.py) | Enter the profile's Robot context once and serve its providers |
| [adapter/transport/](../adapter/transport/) | Discover providers, transfer JSON and bounded NumPy buffers, track per-client operations |

Both processes share a monotonic clock on one trusted computer. The service checks the robot ID on each request. This guards against accidental cross-connections and provides no authentication. Each connection retains up to 128 uncollected final states and releases finished playback handles. Disconnecting cancels that connection's active operations. Stopping the service closes connections before releasing devices.
