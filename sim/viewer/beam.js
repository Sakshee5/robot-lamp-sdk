// In the fixed webcam frame, forward is world -X, right is +Y and up is +Z.
export function projectTarget(target, camera, aspect) {
  if (!target || !camera || !aspect) return null;
  const [x, y, z] = camera.position;
  const depth = x - target.x;
  if (depth <= 0) return null;
  const width = 2 * depth * Math.tan(camera.horizontal_fov_deg * Math.PI / 360);
  return {x: 0.5 + (target.y - y) / width, y: 0.5 - (target.z - z) * aspect / width};
}

export function projectBeam(origin, direction, camera, aspect) {
  if (direction.x >= -1e-6) return null;
  const x = camera.position[0] - camera.distance;
  const travel = (x - origin.x) / direction.x;
  if (travel < 0) return null;
  return projectTarget({x, y: origin.y + travel * direction.y, z: origin.z + travel * direction.z},
                       camera, aspect);
}
