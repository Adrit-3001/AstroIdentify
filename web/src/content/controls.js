/** The gallery and example remain usable when only the poster can be displayed. */
export function setupControls(objects, select) {
  const controls = document.querySelector('.controls');
  const caption = document.querySelector('.caption');
  const hero = document.querySelector('.hero');
  const poster = document.querySelector('.poster');
  const labels = document.querySelector('.labels');
  let requested = 0;
  const images = [poster];

  function describe(index) {
    const { id, name, constellation } = objects[index];
    hero.dataset.object = index;
    controls.style.setProperty('--index', index);
    controls.querySelector('.current').textContent = String(index + 1).padStart(2, '0');
    caption.querySelector('strong').textContent = name;
    caption.querySelector('span').replaceChildren(id, ' · ', constellation);
  }

  // The flight can request Orion without changing the gallery selection.
  async function loadImage(index) {
    if (!images[index]) {
      const image = new Image();
      const { id, smallImage } = objects[index];
      const src = 'assets/' + id.toLowerCase() + '.webp';
      if (smallImage) {
        image.sizes = 'min(88vw, 145vh)';
        image.srcset = `assets/${smallImage.file} ${smallImage.width}w, ${src} ${smallImage.fullWidth}w`;
      }
      image.src = src;
      images[index] = image;
    }
    const image = images[index];
    try {
      await image.decode();
      return image;
    } catch {
      if (image === images[index]) images[index] = null;
      return null;
    }
  }

  async function move(by) {
    const index = (requested + by + objects.length) % objects.length;
    requested = index;
    const image = await loadImage(index);
    if (!image) {
      if (index === requested) {
        requested = Number(hero.dataset.object);
        caption.querySelector('span').textContent = 'Image unavailable';
      }
      return;
    }
    if (index !== requested) return;
    select(index, image);
  }

  describe(0);
  controls.querySelector('.next').addEventListener('click', () => move(1));
  controls.querySelector('.previous').addEventListener('click', () => move(-1));
  controls.addEventListener('keydown', (event) => {
    if (event.key === 'ArrowRight') move(1);
    if (event.key === 'ArrowLeft') move(-1);
  });
  labels.hidden = false;
  labels.addEventListener('click', () => {
    const off = labels.closest('.example').classList.toggle('unlabeled');
    labels.setAttribute('aria-pressed', String(!off));
  });
  function showPoster(index) {
    const next = images[index];
    next.className = 'poster';
    next.alt = '';
    hero.querySelector('.poster').replaceWith(next);
    describe(index);
  }
  return { describe, images, showPoster, move, loadImage };
}

/** Quiet, slightly detuned chord. No audio context exists until the user opts in. */
export function setupSound() {
  if (!window.AudioContext) return;
  const button = document.querySelector('.sound');
  let context;
  let master;
  let enabled = false;
  let fade;
  function create() {
    context = new AudioContext();
    master = context.createGain();
    master.gain.value = 0;
    master.connect(context.destination);
    for (const frequency of [110, 110.17, 164.81, 220, 277.18, 329.63, 440.15]) {
      const tone = context.createOscillator();
      const gain = context.createGain();
      tone.frequency.value = frequency;
      gain.gain.value = 8 / frequency;
      tone.connect(gain).connect(master);
      tone.start();
    }
  }
  function update() {
    const playing = enabled && !document.hidden;
    button.setAttribute('aria-pressed', String(enabled));
    button.querySelector('.sound__label').textContent = enabled ? 'Sound on' : 'Sound off';
    if (!context) return;
    clearTimeout(fade);
    if (playing) context.resume();
    master.gain.setTargetAtTime(playing ? .54 : 0, context.currentTime, playing ? .7 : .08);
    if (!playing) fade = setTimeout(() => context.suspend(), 470);
  }
  button.hidden = false;
  button.addEventListener('click', () => {
    if (!context) create();
    enabled = !enabled;
    update();
  });
  document.addEventListener('visibilitychange', update);
}
