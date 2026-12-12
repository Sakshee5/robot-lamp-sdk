# Architectural decisions

The [SDK](../src/) lets a Python program use a physical device directly. The [adapter](../adapter/) lets the separate [behavior controller](https://github.com/Sakshee5/robot-behavior-controllers) discover and use named resources. The controller decides which behaviors run and which may share a device.

## 1. Keep the SDK independently useful

**Rule of thumb — if you removed the adapter, could you still write a camera or audio application with the SDK?** Yes. Opening devices, reading samples, synchronizing images, calculating XYZ coordinates and playing sound belong in the drivers. The SDK has no runtime imports from the adapter or controller.

For example, a Python application can open `RealSense(rgbd=True)` and call `latest_rgbd()`. It needs no YAML file, robot ID, socket or running controller. A command such as `python -m hardware_sdk demo` uses that same public driver API.

Use the reverse test for a behavior. Can `detect_objects` read `camera.rgb` after the camera changes from a webcam to a RealSense? Yes. The adapter keeps the image format and timestamp semantics consistent. Device selection stays in the adapter profile.

```text
Application in one process           Robot deployment in two processes

Python application                   Behavior controller
      │                                  │  needs camera.rgb
      │                              Adapter client
      │                                  │  loopback, robot ID + resource name
      │                              Adapter service
      │                                  │  CameraAdapter
      ▼                                  ▼
SDK driver                           SDK driver
      │                                  │
      ▼                                  ▼
Physical device                      Physical device
```

## 2. Give the two profiles distinct jobs

The adapter's [desk profile](../adapter/profiles/desk.yaml) selects devices, settings and resources. The controller's `profiles/lamp_noodle/tracking.yaml` selects behavior names. They can change independently.

The service binds its profile to the `--robot` value. The controller gets the robot ID from the parent folder of its behavior profile. For `lamp_noodle/camera.rgb`, the client sends `lamp_noodle` and `camera.rgb` as separate fields. This lets one desk profile serve different robots on separate service ports. Each running service owns one namespace.

The [resource catalog](../adapter/resources.py) describes what the SDK can expose. A profile declares what a particular deployment will expose. Every configured device must list its resources explicitly. Adding a driver feature leaves existing profiles unchanged. The loader rejects empty lists, duplicates, unknown names, names assigned to the wrong device and outputs unsupported by the selected driver.

```yaml
camera:
  type: realsense
  resources: [camera.rgb]
```

This profile opens a single color stream. It leaves the microphone and speaker closed. The hardware service starts all listed devices when it starts, even before a controller connects. Changing behavior profiles does not reconfigure a running hardware service.

## 3. Configure the driver for the requested work

The adapter translates public names into native driver settings. The driver handles the device-specific work. A RealSense uses one capture pipeline even when all three camera resources are selected.

| Selected camera resources | RealSense work |
|---|---|
| `camera.rgb` | Capture color only |
| `camera.rgbd` | Capture a color and depth frameset, align depth to the color grid and convert depth to metres |
| `camera.pointcloud` | Capture color and depth, align depth to the color grid and calculate XYZ. Skip the separate metric depth image |
| All three | Share the frameset and alignment, then produce both metric depth and XYZ |

A point cloud still needs color alignment because the published XYZ grid uses color pixel coordinates. An RGB-D request includes its own color image. It does not implicitly publish a separately readable `camera.rgb` stream. Adding `camera.rgb` enables the `capture_frame` operation, which encodes the exact image the caller checked for freshness.

## 4. Keep the controller interface small

A provider describes its streams, operations and access claims before the controller opens a session. The controller matches these descriptions against the requirements of its enabled behaviors. A missing stream or mismatched data format fails resolution. A behavior reads a stream through `latest(name)` or starts an operation with `start(name, arguments)`.

| Resource | Access | Payload |
|---|---|---|
| `camera.rgb` | Shared read | H × W × 3 uint8 in OpenCV BGR order, matching the detector |
| `camera.rgbd` | Shared read | One BGR image paired with aligned H × W float32 depth in metres |
| `camera.pointcloud` | Shared read | H × W × 3 float32 XYZ in metres |
| `audio.input` | Shared read | Latest mono float32 block, about 20 ms at the declared sample rate |
| `audio.output` | Exclusive write | Mono float32 samples in [−1, 1] at the declared sample rate. The playback handle supports polling and cancellation |

Stream reads return a monotonic timestamp and a sample. Treat samples as read-only. A later read may see another frameset or skip audio blocks. Use the paired RGB-D read for synchronization. The microphone API suits applications that want the latest block. Continuous recording would need a buffered stream.

`camera.session` is an internal claim shared by camera readers. It tracks access to the underlying capture session. The controller arbitrates claims between behaviors. The speaker driver also rejects concurrent playback across clients.

## 5. Give each module one reason to change

| Location | Responsibility |
|---|---|
| [src/](../src/) | Native camera, RealSense and audio drivers, plus the standalone device checks in `__main__.py` |
| [adapter/resources.py](../adapter/resources.py) | Map public names to driver methods, schema IDs and read/write access |
| [adapter/profile.py](../adapter/profile.py) | Validate YAML and construct drivers and providers without opening devices |
| [adapter/providers/camera.py](../adapter/providers/camera.py) | Publish selected camera readers, access claims and snapshot operations |
| [adapter/providers/audio.py](../adapter/providers/audio.py) | Publish audio samples and wrap native playback with controller operation handles |
| [adapter/service.py](../adapter/service.py) | Run the CLI, open devices, register sessions and close them on failure or shutdown |
| [adapter/transport/server.py](../adapter/transport/server.py) | Check the namespace, dispatch requests and cancel playback on disconnect |
| [adapter/transport/client.py](../adapter/transport/client.py) | Give the controller Python providers backed by connections to the service |
| [adapter/transport/wire.py](../adapter/transport/wire.py) | Encode and decode bounded JSON headers and NumPy buffers |
| [adapter/__init__.py](../adapter/__init__.py) | Export the public adapter API, including `connect` and `load_profile` |

The transport assumes one trusted computer. The processes share a monotonic clock and communicate over loopback. Namespaces prevent accidental mix-ups and provide no authentication. A client disconnect cancels its active playback. Stopping the controller leaves the devices open for another client. Stopping the hardware service closes client connections, then releases the devices.

See the [README](../README.md) for commands and the [controller interface](https://github.com/Sakshee5/robot-behavior-controllers/blob/main/docs/adapter-v1.md) for the protocol used by behaviors.
