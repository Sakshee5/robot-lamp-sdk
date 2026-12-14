# Architectural decisions

## Who controls the lamp?

| Layer | Question it answers | Example |
| --- | --- | --- |
| [SDK](../src/robot.py) | How does the robot perform the command? | `nod` dips the shade and lifts it again within joint limits. |
| [Adapter](../adapter/) | Which resources does the operation need to read or write? | `nod` writes `lamp.motion`. |
| [Behavior controller](https://github.com/Sakshee5/robot-behavior-controllers) | Who gets to use those resources, when, and under what conditions? | `acknowledge` can borrow motion from `follow_object` for three nods. |

### What happens when Noodle nods while following a bottle?

1. The controller tracks the bottle and calls `aim_light_at`. The adapter declares a read of `camera.rgb` and a write to `lamp.motion`.
2. You request `acknowledge`. Its `nod` command also needs `lamp.motion`. The controller allows shared reads, but only one behavior can write to a resource at a time.
3. The [laptop controller profile](https://github.com/Sakshee5/robot-behavior-controllers/blob/main/profiles/lamp_noodle/laptop.yaml) lets [`follow_object`](https://github.com/Sakshee5/robot-behavior-controllers/blob/main/src/behavior_controllers/behaviors/follow_object/behavior.py) lend motion to [`acknowledge`](https://github.com/Sakshee5/robot-behavior-controllers/blob/main/src/behavior_controllers/behaviors/acknowledge/behavior.py). The controller pauses steering and transfers motion. Detection continues.
4. After three nods, the controller returns motion to the follower if it’s still active. Steering resumes with a fresh detection. If the target was lost for too long, following has already ended.

A conflicting request defaults to `resource_busy`. The [controller](https://github.com/Sakshee5/robot-behavior-controllers/blob/main/src/behavior_controllers/runtime/resource_manager.py) can transfer several outputs in one loan request, delegate claims to children or wait for resources. The `interrupts` rules in the profile specify which requesters can interrupt which owners and whether automatic requests qualify. The SDK implements cancellation.

**These rules cover requests routed through the controller.** A direct SDK or service call can still [replace an output](understanding_capabilities.md#what-happens-when-commands-overlap) that a behavior is using.

## Why one robot service?

One [Robot](../src/robot.py) can combine a simulated body with a physical camera, microphone, and speaker. A single process opens these devices and shares them with the viewer and clients. A dance can then coordinate motion, light, and sound through one handle.

```text
Interactive mode                    Service mode

Python prompt                       Behavior controller
      │                                      │
      │                               Adapter client
      │                                      │ loopback
      │                               Robot service
      ▼                                      ▼
   SDK Robot                              SDK Robot
      │                                      │
      └─ Read-only viewer                    └─ Read-only viewer
```

Both modes use the [same viewer](../sim/dashboard.py). The Python SDK reads joint limits, speeds, and arm geometry from the [robot model](../sim/robot/) even when there’s no browser. Three.js renders the model. The viewer reads camera frames from the existing capture session.

In service mode, the [lamp adapter](adapter.md) publishes one provider named `robot`. Each client can discover the available streams and operations before it starts work. The native SDK works without the adapter or controller.

## Why keep resource claims separate from playback?

The controller needs to know what an operation will use before granting access. The SDK needs the current pose and light settings to plan the actual movement. Those values can change between discovery and playback.

For example, [`shy`](../src/capabilities/shy.py) builds motion and light tracks from the current pose and brightness. The [operation map](../adapter/capabilities.py) declares both outputs in advance. The [adapter tests](../tests/test_adapter.py) compare those claims with the outputs the SDK actually changes.

A [dance](../src/capabilities/_dance.py) also uses the speaker. The SDK resamples the recording to the speaker rate and starts audio before the body timeline. The two drivers have independent clocks, so device latency can affect timing. One handle tracks all three outputs.

## Adding a lamp capability

| Goal | Where to work |
| --- | --- |
| Add a gesture or light effect | Follow the body example below. |
| Add a device operation | Implement `RobotCapability.start(robot, arguments)` and return a handle, as in [`capture_frame`](../src/capabilities/capture_frame.py). Register it in `robot_capabilities()` when the device is configured. |
| Combine a body gesture with another device | Override `BodyCapability.start()` to coordinate the drivers, as in [`Dance`](../src/capabilities/_dance.py). |
| Decide what to follow, when to nod, or whose action to pause | Add or change a [controller behavior](https://github.com/Sakshee5/robot-behavior-controllers#where-to-extend-it). |

### Add a body gesture

1. Create `src/capabilities/<name>.py`. Subclass [`BodyCapability`](../src/capabilities/base.py), set `name` to the filename stem, and write a description. Commands take no arguments by default. For a parameter schema, see [`set_light`](../src/capabilities/set_light.py).
2. Implement `run(self, body, arguments)`. Read `body.pose` and `body.light`, then return one `body.play(...)` call. Each track is a list of `(duration_in_seconds, targets)` pairs. Omitted settings retain their previous values. See [`nod`](../src/capabilities/nod.py) for motion or [`shy`](../src/capabilities/shy.py) for both tracks.
3. Import and instantiate the class in [`build_registry()`](../src/capabilities/registry.py). Update the inventory and test the gesture in [test_lamp.py](../tests/test_lamp.py). You can now call it through `robot.start()`.
4. To publish it, add the operation, schema IDs, and required resources to [`ROBOT_OPERATIONS`](../adapter/capabilities.py). Check the claims in [test_adapter.py](../tests/test_adapter.py) and [inspect the selected profile](adapter.md#inspect-a-profile).

Keep `run()` short. It executes under the lamp lock. Return the handle immediately so [playback](../src/body/playback.py) can proceed while callers poll or cancel. The SDK validates the tracks and applies joint speed limits before replacing any body output.

## Integrate another SDK

A third-party SDK can keep its existing API. Its adapter can live in a separate package and translate native calls into the same provider interface. A behavior can run on either robot if the required streams, operations, schemas, and units match.

The lamp registers its connector in [pyproject.toml](../pyproject.toml). See the controller’s [adapter contract](https://github.com/Sakshee5/robot-behavior-controllers/blob/main/docs/adapter-v1.md) for registration, discovery, and session requirements.
