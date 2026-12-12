# Robot lamp SDK

Standalone simulated five-joint lamp, motion timelines, aiming, lights and model assets. The native Lamp API supports the original compositions. The v1 adapter exposes nod, calibrated aim_light_at, set_light and lamp.state.

```powershell
uv sync --locked
uv run python -m unittest discover -s tests
npm.cmd --prefix sim ci --ignore-scripts
node --test sim/test/beam.test.js
```

```python
from robot_lamp_sdk.adapter import LampAdapter

lamp = LampAdapter("lamp_noodle")
print(lamp.describe())
with lamp.open() as session:
    nod = session.start("nod", {})
    print(nod.poll())
    nod.cancel()
```

The default calibration approximates a fixed camera looking at a plane 0.60 m away. Use Calibration for a different mount or pass calibration=None to omit image aiming. The native Lamp API uses base-frame meters. The adapter uses normalized image points.

The optional sim/ directory owns the Three.js scene and beam. The sibling behavior_controllers project serves these files with the dashboard from an editable checkout. Headless SDK use needs no browser dependencies. Find the interface specification in behavior_controllers/docs/adapter-v1.md.
