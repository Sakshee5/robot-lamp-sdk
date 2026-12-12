import {projectTarget} from './beam.js';

const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
const overlay = document.querySelector('#overlay');
const spot = document.querySelector('#beam-spot');
const marker = document.querySelector('#aim-marker');
const status = document.querySelector('#aim-state');
let aspect;

async function get(path) {
  const response = await fetch(path);
  if (!response.ok) {
    const detail = response.headers.get('Content-Type') === 'application/json' && (await response.json()).error;
    throw Error(detail || 'Unable to load ' + path);
  }
  return response;
}

async function preview() {
  const image = document.querySelector('#preview');
  const message = document.querySelector('figcaption');
  document.querySelector('figure').hidden = false;
  while (true) {
    try {
      const response = await get('/camera.jpg');
      const url = URL.createObjectURL(await response.blob());
      try {
        image.src = url;
        await image.decode();
      } finally { URL.revokeObjectURL(url); }
      aspect = image.naturalWidth / image.naturalHeight;
      image.parentElement.style.setProperty('--aspect', aspect);
      image.hidden = false;
      message.hidden = true;
      await wait(80);
    } catch (error) {
      aspect = undefined;
      overlay.hidden = true;
      image.hidden = true;
      message.hidden = false;
      message.textContent = error.message + ' · Retrying…';
      await wait(700);
    }
  }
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
  const {createScene} = await import('/sim/scene.js');
  const model = await (await get('/model')).json();
  const draw = await createScene(document.querySelector('canvas'), model);
  while (true) {
    const state = await (await get('/state')).json();
    const beam = draw(state, aspect);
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
  overlay.hidden = true;
  const message = document.querySelector('#error');
  message.textContent = error.message;
  message.hidden = false;
}
