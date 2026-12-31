# AstroIdentify website pages

These pages are live at [astroidentify.space](https://astroidentify.space). Most of this file is about
the landing page; the upload workspace is described in
[docs/REFERENCE.md](../docs/REFERENCE.md#website-upload-analyze-download).

The landing page uses plain HTML, CSS, and JavaScript modules. There is no build step.
The sky uses WebGL2, with local images as a fallback. All fonts, photographs, and
scripts are served locally.

## Run

ES modules don't load from `file://`, so serve the folder:

```bash
python3 web/serve.py
```

Open <http://127.0.0.1:8765/>. Use the project virtual environment for the upload API.

## Explore the sky

- Drag the object or focus the sky with Tab and use the arrow keys to rotate it.
  Each object stays on view for nine seconds before the next transition. Pause motion stops the cycle.
  The arrow buttons switch between the Pinwheel Galaxy, Orion Nebula, and Hercules
  Cluster. With a gallery button focused, use Left and Right to change objects.
- **The intro plays once on a fresh visit** (a link, a typed URL, or a new tab). A reload or
  back/forward opens directly on the gallery, as do `?nointro`, `?t=`, a `#section` link,
  and reduced motion.
- **Play intro** follows the comet through Orion dust to the currently selected object.
  The flight takes about nine seconds. **Skip intro** or Escape returns to the gallery.
  **Analyze an image** opens the existing upload workspace.
- **Pause motion** freezes the sky. Reduced motion starts with a still view, disables
  the intro, and changes objects immediately. Rendering stops while the hero is offscreen.
- **Sound off** toggles a synthesized ambient chord. Audio starts only on request.
- The **Labels** switch under **How it works** shows or hides two example annotations.
  They illustrate the interface. They are independent of the analysis pipeline.

## Debug and test

To run the same headless motion tests as CI, install the browser once in a Python
virtual environment from the repository root:

```sh
python -m pip install playwright==1.62.0
python -m playwright install chromium
```

Run `python scripts/run_web_tests.py` with port 8765 free. The runner starts
and stops the static server, prints the page output and exits unsuccessfully on
failure or timeout. Set `CHROMIUM_PATH` to use an existing Chromium executable.
The suite checks motion and layout logic in a browser. It does not render the
WebGL sky or compare fallback images.

| Parameter | Effect |
| --- | --- |
| `?t=1.0` | Freeze the optional flight one second into the comet intro |
| `?t=4.8` | Inspect the nebula and light trails at cruising speed |
| `?t=6.1` | Inspect the handoff from the dust to the approaching wireframe |
| `?nointro` | Hide Play intro and measure debug time from the start of the star flight |
| `?reduced` | Simulate reduced motion |
| `?hud` | Show the clock, speed, and flight phase |

Run the [browser tests](http://127.0.0.1:8765/tests/) to check the gallery transition,
rapid selections, still mode, layout, camera timing, star trails, wordmark, and comet
trajectory. The page title becomes `PASS` or `FAIL`.

## Tuning

The scene and flight settings live in [src/config.js](src/config.js).

| Goal | Change |
| --- | --- |
| Initial viewing angles | `objects` |
| Scene transitions and spin | `orbit.transitionSeconds`, `orbit.spinPerSecond` |
| Particle count | `quality.desktop.particles` and `quality.mobile.particles` |
| When the dot leaves the i | `cometIntro.path.detachAtSeconds` |
| Shape and speed of the loop | `cometIntro.path.loop`: keys `{ at, x, y }` in word units |
| Where it flies off to | `cometIntro.path.exit`: keys `{ at, x, y, depth }` in screen fractions |
| Dot-to-comet transition | `cometIntro.ignition.delaySeconds`, `.seconds` |
| Comet shine | `cometIntro.glow.intensity`, `.peakAtSeconds`, `.durationSeconds` |
| How fast the camera catches up | `cometIntro.cameraFollow.delaySeconds`, `.stiffness`, `.dampingRatio` |
| Shorter or longer intro | `cometIntro.handoff.flightStartsAtSeconds`, `cometIntro.logo.fadeStartSeconds` |
| Turn the intro off | `cometIntro.enabled: false` |
| Time at full speed | `flight.peakHoldSeconds` |
| When the destination appears | `cometIntro.passage.arrivalLeadSeconds` before braking and `arrivalFadeSeconds` for the fade |
| Slower flight | `flight.peakSpeed` down (e.g. 40), `flight.slowdownSeconds` up (e.g. 4.5) |
| Shorter trails | `trails.exposureSeconds` down (e.g. 0.035), `trails.maxLengthPx` down |
| Denser sky | `stars.visibleCount` up (e.g. 14000); phones use `quality.mobile.starCountScale` |

The optional intro and flight share one clock.
- **The comet intro** (`src/intro/introTimeline.js`) runs on seconds since the first frame.
- **The flight** (`src/timeline.js`) runs on that time minus
  `cometIntro.handoff.flightStartsAtSeconds`.

So the comet, camera turn, wordmark, trails and text reveal stay in sync. The flight settings
work the same with the intro on or off. With the intro on, the camera accelerates from rest
and reaches `flight.openingSpeed` exactly at the handoff, with matching acceleration, so there
is no second launch.

Changing `flight.slowdownSeconds` also moves the text reveal, because the reveal is set as a
fraction of the slowdown (`textReveal.startAtSlowdownProgress`).

**The comet's path** (`cometIntro.path`) is one smooth spline through three groups of keys:
- **Start:** the dot above the lowercase i. Its position is measured from the rendered text,
  so it is exact in whatever font is in use. The comet leaves it from rest at
  `detachAtSeconds`.
- **Loop** (`loop`), in word units: x −1 is the left end of the word and +1 the right end;
  y −1 is the top of the letters and +1 the bottom. Anything outside ±1 is clear of the text,
  and the loop scales with the word on every screen. The last loop key is where the comet
  starts pulling away; the camera follow delay counts from it.
- **Exit** (`exit`), in screen fractions as seen before the camera turns, plus `depth` in
  world units. The last two keys share `x`/`y`: that ray is the outbound heading. The
  camera's starting direction is derived so that turning to follow it lines up with the
  flight's vanishing point.

Keys far apart in space but close in time make the comet fast.

**How the dot detaches** (`src/intro/wordmark.js`). The wordmark stays real HTML text.
- At detach, the dot is clipped off the in-word i, and a copy of the same glyph, clipped to
  show only its dot, takes its place. Together they look exactly like the original letter.
- That copy then follows the comet's path and fades as the WebGL comet ignites in the same
  spot. The comet's tail grows out of it.

## Structure

```text
web/
  index.html            page content (accessible HTML above the canvas)
  analyze.html          upload workspace: progress, results and display options
  privacy.html          what happens to uploads; keep it true when the server changes
  404.html              page for unknown addresses; its paths start at the site root
  robots.txt            keeps crawlers out of /api/
  styles.css            page layout and typography
  assets/               locally hosted WebP images, brand mark, fonts and licenses
  src/config.js         scene and motion settings
  src/timeline.js       flight: speed curve -> distance, phases, reveal schedule (pure functions of t)
  src/intro/            comet intro: its timeline (logo, ignition, glow, camera follow, stars),
                        its view geometry (comet spline, starting camera orientation) and the
                        wordmark's detaching dot (wordmark.js)
  src/camera.js         camera offsets and turn for a moment and one exposure earlier; pointer spring
  src/math3.js          small 3-D rotation helpers
  src/scene/            WebGL rendering, projection, stars, deep-sky objects and comet
  src/scene/passage.js  cloud layers and the light that leads into the destination
  src/scene/orbit.js    object selection, rotation and gallery transitions
  src/content/controls.js  gallery controls, example labels, opt-in audio
  src/content/reveal.js applies the timeline to the headline, tagline and action
  src/main.js           clock, wiring, reduced motion, resize, debug parameters
  tests/                browser-run motion tests
```

## Rendering and credits

A volume of stars wraps around the camera. Each point sprite covers the star's
apparent motion over one exposure, so nearby stars streak during the flight and
distant stars near the heading stay point-like.

The flight samples the local Orion image at four depths. Each layer moves according
to the camera's distance and orientation. The light in the clouds follows the
comet and aligns with the approaching object's center as the clouds clear.
The texture is shared with the gallery and loads during the opening wordmark.
If it isn't ready when the camera turns, the flight continues through the star field.

The deep-sky shader samples the photographs for color and stellar density.
The viewing angles, depths, lighting, wireframe, and motion are artistic choices.
All three images are local WebP conversions of [ESA/Hubble material](https://esahubble.org/copyright/)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

- [Pinwheel Galaxy](https://esahubble.org/images/heic0602a/) — European Space Agency & NASA
- [Orion Nebula](https://esahubble.org/images/heic0601a/) — NASA, ESA, M. Robberto (Space
  Telescope Science Institute/ESA) and the Hubble Space Telescope Orion Treasury Project Team
- [Hercules Cluster](https://esahubble.org/images/opo0840a/) — NASA, ESA, and the Hubble
  Heritage Team (STScI/AURA)

The files with a width in their name (`m101-1200.webp`, `m101-1600.webp`, `m13-1080.webp`,
`m42-720.webp`) are smaller copies of the same images, chosen by the browser with `srcset`.
The link preview `share.jpg` (1200×630) uses the Pinwheel Galaxy image and carries its credit.
`apple-touch-icon.png` is `mark.svg` on the page background. `404.html` shows the Orion Nebula image,
with its credit, behind a constellation drawn for the page.

Some apps only show link previews with full addresses, so the site's address is written in the head
of `index.html` and `analyze.html` (marked `SITE URL`).

The Inter and Instrument Serif Latin subsets come from Fontsource. The SIL Open
Font License files are in [assets](assets/).
