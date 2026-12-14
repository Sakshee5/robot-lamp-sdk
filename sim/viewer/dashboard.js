import {projectTarget} from './beam.js';

const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
const overlay = document.querySelector('#overlay');
const spot = document.querySelector('#beam-spot');
const marker = document.querySelector('#aim-marker');
const status = document.querySelector('#aim-state');
const connection = document.querySelector('#connection');
const motion = document.querySelector('#motion');
const light = document.querySelector('#light');
const errorMessage = document.querySelector('#error');
const caption = document.querySelector('figcaption');
let aspect;
let resetView;

// The controller reserves two rectangles in one iframe. Keep the camera,
// model and beam projection together, without forwarding frames or state.
if (parent !== window) {
  const stage = document.querySelector('#stage');
  const figure = document.querySelector('figure');
  window.addEventListener('message', ({source, origin, data}) => {
    if (source !== parent || !/^http:\/\/127\.0\.0\.1:\d+$/.test(origin)) return;
    if (data?.type === 'reset-view') return resetView?.();
    if (data?.type !== 'viewer-layout') return;
    document.body.classList.add('embedded');
    const views = data.viewports ?? data; // Older controllers sent the two rectangles at top level.
    for (const [element, rect] of [[stage, views.stage], [figure, views.camera]]) {
      for (const key of ['top', 'left', 'width', 'height']) {
        element.style[key] = (rect?.[key] ?? 0) + 'px';
      }
    }
    figure.style.setProperty('--frame-height', (views.camera?.height ?? 0) + 'px');
    caption.textContent = figure.classList.contains('live') ? 'Live' : 'Connecting';
  });
}

async function get(path) {
  const response = await fetch(path);
  if (!response.ok) {
    const detail = response.headers.get('Content-Type') === 'application/json' && (await response.json()).error;
    throw Error(detail || 'Unable to load ' + path);
  }
  return response;
}

async function preview() {
  const figure = document.querySelector('figure');
  const image = document.querySelector('#preview');
  const message = document.querySelector('#camera-message');
  figure.hidden = false;
  while (true) {
    try {
      const response = await get('/camera.jpg');
      const url = URL.createObjectURL(await response.blob());
      try {
        image.src = url;
        await image.decode();
      } finally { URL.revokeObjectURL(url); }
      aspect = image.naturalWidth / image.naturalHeight;
      figure.style.setProperty('--aspect', aspect);
      figure.classList.add('live');
      if (document.body.classList.contains('embedded') && caption.textContent !== 'Live') caption.textContent = 'Live';
      image.hidden = false;
      message.hidden = true;
      await wait(80);
    } catch (error) {
      aspect = undefined;
      figure.classList.remove('live');
      if (document.body.classList.contains('embedded')) caption.textContent = 'Offline';
      overlay.hidden = true;
      image.hidden = true;
      image.removeAttribute('src');
      message.hidden = false;
      message.textContent = error.message + ' · Retrying…';
      await wait(700);
    }
  }
}

function updateReadouts(state) {
  if (!connection.classList.contains('live')) {
    connection.textContent = 'Live';
    connection.classList.add('live');
    motion.hidden = light.hidden = false;
    errorMessage.hidden = true;
  }
  const pose = state.motion || (state.is_neutral ? 'Neutral' : 'Holding pose');
  const effect = state.light_effect && state.light_effect !== state.motion ? ' · ' + state.light_effect : '';
  const led = 'LED ' + Math.round(state.led.brightness * 100) + '%' + effect;
  if (motion.textContent !== pose) motion.textContent = pose;
  if (light.textContent !== led) light.textContent = led;
  light.style.setProperty('--led', state.led.color);
}

function place(element, point) {
  // Allow for roundoff when the beam hits an exact edge pixel.
  element.hidden = !point || !(point.x >= -1e-8 && point.x <= 1 + 1e-8 &&
                               point.y >= -1e-8 && point.y <= 1 + 1e-8);
  if (element.hidden) return;
  element.style.left = point.x * 100 + '%';
  element.style.top = point.y * 100 + '%';
}

async function scene() {
  document.querySelector('footer').hidden = false;
  const {createScene} = await import('/sim/scene.js');
  const model = await (await get('/model')).json();
  const draw = await createScene(document.querySelector('canvas'), model);
  resetView = draw.resetView;
  while (true) {
    let state;
    try {
      state = await (await get('/state')).json();
    } catch (error) {
      connection.textContent = 'Reconnecting…';
      connection.classList.remove('live');
      motion.hidden = light.hidden = overlay.hidden = true;
      errorMessage.textContent = error.message;
      errorMessage.hidden = false;
      await wait(700);
      continue;
    }
    const beam = draw(state, aspect);
    updateReadouts(state);
    if (model.webcam && aspect) {
      const {brightness, color} = state.led;
      place(spot, brightness > 0 ? beam : null);
      spot.style.setProperty('--beam-color', color);
      spot.style.opacity = brightness;
      place(marker, projectTarget(state.aim_target, model.webcam, aspect));
      status.hidden = !state.aim_target && !spot.hidden;
      status.textContent = !brightness ? 'Light off' : state.motion === 'aim_light_at' ? 'Aiming…'
        : spot.hidden ? 'Beam outside frame' : state.aim_target ? 'At target' : '';
      overlay.hidden = false;
    }
    await wait(33);
  }
}

try {
  const {camera, lamp} = await (await get('/info')).json();
  if (camera) preview();
  if (lamp) await scene();
  else if (camera) document.body.classList.add('camera-only');
  else throw Error('No lamp state or camera stream is available.');
} catch (error) {
  document.querySelector('footer').hidden = overlay.hidden = true;
  errorMessage.textContent = error.message;
  errorMessage.hidden = false;
}
