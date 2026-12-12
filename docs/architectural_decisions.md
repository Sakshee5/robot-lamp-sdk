# Architectural decisions

## One robot, one endpoint

A desk lamp can use a simulated body, a physical camera and laptop audio at the same time. The robot service owns these components and advertises them under one ID, such as `lamp_noodle`. A deployment selects components in [one profile](../adapter/profiles/desk.yaml). The controller connects to a single loopback port. No driver needs its own repository, namespace or service.

The [native SDK](../src/) owns device operations. The [adapter](../adapter/) publishes a selection of those operations. The [behavior controller](https://github.com/Sakshee5/robot-behavior-controllers) chooses goals, coordinates work and arbitrates competing behaviors.

```text
Standalone application                     Behavior controller
        │                                    │  lamp_noodle
        │                                    ▼
        │                             Adapter client
        │                                    │  loopback
        │                             Robot service
        │                                    │
        ▼                                    ▼
Robot or individual drivers         Body, camera and audio providers
        │                                    │
        └───────────────┬────────────────────┘
                        ▼
        Lamp, camera, microphone, speaker
```

**Rule of thumb** — if you removed the adapter, could another application still use the drivers, move the body and run its gestures? It should. The native modules never import the controller or adapter. Conversely, switching from a webcam to a RealSense should leave a behavior that consumes color frames unchanged.

## Resources, capabilities and behaviors

A resource is something an operation can read or control. A capability is an operation the robot knows how to perform. A behavior decides when to use those operations, how to combine them and what to do when something changes.

| Resource | Access | Meaning |
|---|---|---|
| `lamp.motion` | Exclusive write | Five-joint pose and motion timeline |
| `lamp.led` | Exclusive write | Brightness, color and timed effects |
| `lamp.state` | Shared read | Joint angles in degrees, LED state, active tracks, neutral status and aim target |
| `camera.rgb` | Shared read | H × W × 3 uint8 in OpenCV BGR order |
| `camera.rgbd` | Shared read | One BGR image paired with aligned H × W float32 depth in metres |
| `camera.pointcloud` | Shared read | H × W × 3 float32 XYZ in metres on the color grid |
| `audio.input` | Shared read | Latest mono float32 block, about 20 ms at the declared sample rate |
| `audio.output` | Exclusive write | Mono float32 samples in [−1, 1] at the declared sample rate |

The [native catalog](../src/capabilities/catalog.py) records which output tracks each capability drives. The [adapter](../adapter/capabilities.py) translates motion to `lamp.motion` and lighting to `lamp.led`. A nod and a blink can overlap. A dance needs both outputs. The profile lists names only. Validation rejects a dance if either resource is missing. The native `stop` freezes both tracks. The controller cancels individual operation handles so it can interrupt one client's motion without stopping another client's light effect.

A behavior profile can list a published skill such as `nod` directly. More complex behaviors add policy. For example, `acknowledge` borrows motion from `follow_object`, nods three times and returns control. The SDK knows how to nod. The controller decides whether a nod can interrupt another task.

## Why following stays in the controller

A mounted camera changes calibration. It does not determine which object to track or how long to wait after losing it. The controller's detector reads `camera.rgb`. The follower selects a track, checks freshness and asks the body to aim. A future onboard tracking loop could become a native capability while target selection and interruption remain controller decisions.

The native lamp accepts base-frame coordinates in metres or angular offsets. The adapter accepts normalized image coordinates and aspect ratio, then projects onto a fixed plane 0.60 m from the simulated camera. This is a desktop approximation. A different camera mount needs its own calibration. Pointing consumes motion even if brightness stays unchanged.

## Two kinds of profile

The [robot profile](../adapter/profiles/desk.yaml) declares devices, their resources and permitted body capabilities. Each device must list its resources. Omit a device to leave it closed. A new capability added to the SDK remains unavailable in the desk deployment until selected. The built-in demo pairs a simulated body with a synthetic color camera for development.

A controller profile lists behaviors by name. Its parent folder supplies the robot ID. The controller checks dependencies and schemas against the remote inventory before opening sessions. Switching behavior profiles leaves the robot service running.

The service opens a single capture worker per camera. A color-only RealSense skips depth. RGB-D adds synchronization, alignment and metric conversion. XYZ needs aligned depth even when RGB-D is hidden, and skips the separate metric image in that case. Selecting all three shares one frameset. Each read returns a monotonic timestamp and a sample to treat as read-only. Separate reads may observe different frames. Use the paired RGB-D read for synchronization.

`camera.session` is an internal shared claim. `capture_frame` encodes the exact image whose timestamp the controller checked. Microphone reads can skip blocks. Continuous recording would require buffering.

## File map

| File or folder | Responsibility |
|---|---|
| [src/robot.py](../src/robot.py) | Own the standalone body and optional peripheral lifetimes |
| [src/body/](../src/body/) | Model geometry, pointing, speed-limited timelines and lamp execution |
| [src/camera/](../src/camera/) and [src/audio/](../src/audio/) | Device drivers and simulated camera |
| [src/capabilities/](../src/capabilities/) | Primitive actions, gestures, idle movement and synchronized dance scores |
| [src/models/](../src/models/) and [sim/](../sim/) | URDF and mesh assets, plus the optional Three.js viewer |
| [adapter/resources.py](../adapter/resources.py) | Public resource names, data formats and access modes |
| [adapter/profile.py](../adapter/profile.py) | Bind a device selection to a namespace without opening hardware |
| [adapter/providers/](../adapter/providers/) | Describe streams, start and cancel operations, apply calibration |
| [adapter/service.py](../adapter/service.py) | Open the selected providers, register them and unwind on failure |
| [adapter/transport/](../adapter/transport/) | Discover providers, transfer JSON and bounded NumPy buffers, track per-client operations |

Both processes share a monotonic clock on one trusted computer. The service checks the robot ID on each request. This guards against accidental cross-connections and provides no authentication. It serializes operation requests across clients. Disconnecting cancels that connection's active operations. Stopping the service closes connections before releasing devices.
