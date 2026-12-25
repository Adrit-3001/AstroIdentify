/**
 * A fresh visit (link, typed URL, new tab) plays the comet intro once; a reload or back/forward
 * opens directly on the gallery. Play intro replays the full comet flight at any time.
 * index.html decides which before first paint and marks it with html.intro-autoplay.
 */
import { createCamera } from './camera.js';
import { LANDING_CONFIG as config } from './config.js';
import { setupControls, setupSound } from './content/controls.js';
import { createReveal } from './content/reveal.js';
import { createIntroTimeline } from './intro/introTimeline.js';
import { createWordmark } from './intro/wordmark.js';
import { createOrbit } from './scene/orbit.js';
import { createRenderer } from './scene/renderer.js';
import { createTimeline } from './timeline.js';

const params = new URLSearchParams(location.search);
const reducedQuery = window.matchMedia('(prefers-reduced-motion: reduce)');
const frozenTime = params.has('t') ? Number(params.get('t')) : null;
const autoplayRequested = document.documentElement.classList.contains('intro-autoplay');
const clearAutoplay = () => document.documentElement.classList.remove('intro-autoplay');

function pickQuality() {
  const { mobile, desktop } = config.quality;
  return Math.min(innerWidth, innerHeight) < mobile.maxWidthPx ? mobile : desktop;
}

async function start() {
  try {
    await setup();
  } catch (error) {
    clearAutoplay();
    throw error;
  }
}

async function setup() {
  const reduced = reducedQuery.matches || params.has('reduced');
  document.documentElement.toggleAttribute('data-still', reduced);
  const introEnabled = config.cometIntro.enabled && !reduced && !params.has('nointro');
  const timeline = createTimeline(config, { leadIn: introEnabled });
  const intro = createIntroTimeline(config, timeline, { enabled: introEnabled });
  const camera = createCamera(config, timeline, { reducedMotion: reduced, intro });
  const orbit = createOrbit(config.orbit);
  const hero = document.querySelector('.hero');
  const canvas = document.getElementById('sky');
  const introMark = document.querySelector('.intro-mark');
  const quietZone = document.querySelector('.quiet-zone');
  const revealEls = [...hero.querySelectorAll('[data-reveal]')];
  const play = hero.querySelector('.play-intro');
  const skip = hero.querySelector('.skip');
  const pause = hero.querySelector('.pause');
  const zone = hero.querySelector('.orbit-control');
  const settledG = intro.handoffAt + timeline.settledTime;
  const state = { time: frozenTime ?? settledG, frames: 0, firstFrameAt: null };
  window.__landing = { config, timeline, intro, state, orbit };
  let renderer;
  let paused = reduced;
  let visible = true;
  let lastTimestamp = null;
  let pending = false;
  let opening = false;
  let pausedBeforeFlight = false;
  let reveal;
  let shown = 0;
  let dwell = 0;
  let dragging = false;
  const hud = params.has('hud') ? createHud() : null;
  const wordmark = introEnabled ? createWordmark(introMark) : null;
  const gallery = setupControls(config.objects, (index, image) => {
    dwell = 0;
    if (!renderer) {
      gallery.showPoster(index);
      return;
    }
    renderer.loadTexture(index, image);
    orbit.select(index, paused || reduced || frozenTime !== null);
    requestFrame();
  });
  setupSound();
  try {
    await gallery.images[0].decode();
    renderer = createRenderer(canvas, config, pickQuality(), { introEnabled });
    renderer.loadTexture(0, gallery.images[0]);
  } catch (error) {
    document.documentElement.classList.remove('sky-loading');
    clearAutoplay();
    console.warn('[AstroIdentify] Using still imagery:', error);
    renderer = null;
    return;
  } finally {
    hero.querySelector('.controls').hidden = false;
  }
  Object.assign(window.__landing, { renderer, camera, wordmark });
  play.hidden = !introEnabled || frozenTime !== null;
  zone.hidden = false;
  zone.tabIndex = 0;
  pause.hidden = reduced || frozenTime !== null;

  function applyLayout() {
    if (!renderer) return;
    const rect = canvas.getBoundingClientRect();
    renderer.resize(rect.width, rect.height, window.devicePixelRatio);
    if (opening && wordmark && !introMark.hidden) {
      renderer.setIntroAnchor(wordmark.measure(rect.width, rect.height));
    }
    requestFrame();
  }

  function setPaused(value) {
    paused = value;
    if (paused) orbit.settle();
    pause.title = paused ? 'Resume motion' : 'Pause motion';
    pause.setAttribute('aria-label', pause.title);
    lastTimestamp = null;
    requestFrame();
  }

  function playFlight() {
    if (!introEnabled) return;
    hero.scrollIntoView({ behavior: 'instant' });
    opening = true;
    pausedBeforeFlight = paused;
    orbit.settle();
    hero.classList.add('is-opening', 'replayed');
    state.time = 0;
    // Decode during the wordmark. A slow or unavailable texture must never stall
    // the flight or suddenly pop into view halfway through the passage.
    const dust = renderer.passageIndex;
    if (dust >= 0) gallery.loadImage(dust).then((image) => {
      if (image && renderer && (state.time < intro.moments.turnStart || frozenTime !== null)) {
        renderer.loadTexture(dust, image);
        requestFrame();
      }
    });
    reveal = createReveal(revealEls, quietZone, timeline, config);
    introMark.hidden = false;
    skip.hidden = false;
    skip.focus({ preventScroll: true });
    for (const el of revealEls) el.inert = true;
    applyLayout();
    setPaused(false);
    draw();
  }

  function finishFlight() {
    if (!opening) return;
    opening = false;
    if (!reveal.done) state.time = settledG;
    introMark.hidden = true;
    reveal.finish();
    for (const el of revealEls) el.inert = false;
    if (document.activeElement === skip) play.focus({ preventScroll: true });
    skip.hidden = true;
    setPaused(pausedBeforeFlight);
  }

  play.addEventListener('click', playFlight);
  skip.addEventListener('click', finishFlight);
  pause.addEventListener('click', () => setPaused(!paused));
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') finishFlight();
  });

  function draw() {
    const g = state.time;
    const t = g - intro.handoffAt;
    const cam = camera.frameAt(t);
    // Keep the wire visible through the approach, then dissolve into the photograph.
    const grid = opening ? intro.gridVisibility(g) : 0;
    const scene = orbit.frame(reduced || frozenTime !== null, grid);
    if (shown !== scene.index) {
      shown = scene.index;
      gallery.describe(shown);
    }
    renderer.render(cam, {
      scene,
      approachDistance: timeline.approachDistance,
      brightness: intro.skyBrightness(g),
      starReveal: intro.starReveal(g),
      passage: opening ? intro.passageVisibility(g) : 0,
      deepSky: intro.deepSkyVisibility(g),
      comet: opening
        ? { g, visibility: intro.cometVisibility(g), ignition: intro.ignitionAt(g), glow: intro.glowAt(g) }
        : null,
    });
    if (opening) {
      if (!introMark.hidden) {
        const position = g >= intro.moments.detach ? renderer.cometScreenPosition(g, cam.turn) : null;
        wordmark.update(position !== null, position, 1 - intro.ignitionAt(g));
        const opacity = intro.logoOpacity(g);
        introMark.style.opacity = String(opacity);
        introMark.hidden = opacity <= 0;
      }
      reveal.update(t);
      if (reveal.done) finishFlight();
    }
    if (hud) hud.textContent = hudText(timeline, intro, g);
  }

  function frame(timestamp) {
    pending = false;
    if (!renderer || !visible || document.hidden) return;
    const dt = paused || frozenTime !== null || lastTimestamp === null
      ? 0 : Math.min(.1, (timestamp - lastTimestamp) / 1000);
    lastTimestamp = timestamp;
    if (!state.frames) state.firstFrameAt = performance.now();
    state.time += dt;
    camera.stepSpring(dt);
    orbit.step(dt);
    if (opening || dragging || orbit.moving) dwell = 0;
    else dwell += dt;
    if (dwell >= config.orbit.dwellSeconds) {
      dwell = 0;
      gallery.move(1);
    }
    draw();
    if (!state.frames) {
      hero.classList.add('ready');
      document.documentElement.classList.remove('sky-loading');
    }
    state.frames++;
    if (!paused && frozenTime === null) requestFrame();
  }

  function requestFrame() {
    if (pending || !renderer || !visible || document.hidden) return;
    pending = true;
    requestAnimationFrame(frame);
  }

  new ResizeObserver(applyLayout).observe(canvas);
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    if (!visible) finishFlight();
    lastTimestamp = null;
    requestFrame();
  }).observe(hero);
  document.addEventListener('visibilitychange', () => {
    lastTimestamp = null;
    requestFrame();
  });

  if (camera.parallaxEnabled && window.matchMedia('(pointer: fine)').matches) {
    hero.addEventListener('pointermove', (e) => {
      camera.setPointer((e.clientX / innerWidth) * 2 - 1, (e.clientY / innerHeight) * 2 - 1);
    });
    hero.addEventListener('pointerleave', () => camera.setPointer(null, null));
  }

  zone.addEventListener('keydown', (event) => {
    const movement = {
      ArrowLeft: [-.04, 0], ArrowRight: [.04, 0],
      ArrowUp: [0, -.05], ArrowDown: [0, .05],
    }[event.key];
    if (!movement) return;
    event.preventDefault();
    dwell = 0;
    orbit.drag(...movement);
    requestFrame();
  });
  let x, y;
  zone.addEventListener('pointerdown', (e) => {
    if (e.button !== 0 || !e.isPrimary) return;
    zone.setPointerCapture(e.pointerId);
    dragging = true;
    orbit.setDragging(!paused);
    x = e.clientX;
    y = e.clientY;
  });
  zone.addEventListener('pointermove', (e) => {
    if (!zone.hasPointerCapture(e.pointerId)) return;
    orbit.drag((e.clientX - x) / zone.offsetWidth, (e.clientY - y) / zone.offsetHeight);
    x = e.clientX;
    y = e.clientY;
    requestFrame();
  });
  zone.addEventListener('lostpointercapture', () => { dragging = false; orbit.setDragging(false); });

  reducedQuery.addEventListener('change', () => window.location.reload());
  canvas.addEventListener('webglcontextlost', (e) => {
    e.preventDefault();
    finishFlight();
    hero.classList.remove('ready');
    renderer = null;
    gallery.showPoster(shown);
    play.hidden = pause.hidden = zone.hidden = true;
  });
  canvas.addEventListener('webglcontextrestored', () => window.location.reload());

  applyLayout();
  if (introEnabled && frozenTime !== null && frozenTime < settledG) {
    playFlight();
    state.time = frozenTime;
    document.fonts.ready.then(applyLayout);
  } else if (introEnabled && autoplayRequested && frozenTime === null) {
    playFlight();
    document.fonts.ready.then(applyLayout);
  }
  clearAutoplay();
  requestFrame();
}

function createHud() {
  const el = document.createElement('pre');
  el.style.cssText =
    'position:fixed;right:8px;bottom:8px;margin:0;padding:6px 8px;font:11px/1.4 ui-monospace,monospace;' +
    'color:#9fb0d8;background:rgba(0,0,0,.6);border-radius:6px;z-index:10;pointer-events:none';
  document.body.append(el);
  return el;
}

function hudText(timeline, intro, g) {
  const t = g - intro.handoffAt;
  const { accelerationEnd, slowdownStart, flightEnd } = timeline.phases;
  const phase =
    t < 0 ? 'comet intro' : t < accelerationEnd ? 'accelerate' : t < slowdownStart ? 'peak' : t < flightEnd ? 'slowdown' : 'ambient';
  return (
    `g ${g.toFixed(3)} s  (flight t ${t.toFixed(3)} s)\n` +
    `speed ${timeline.speedAt(t).toFixed(2)} u/s\nturn ${intro.turnProgress(g).toFixed(3)}\nphase ${phase}`
  );
}

start();
