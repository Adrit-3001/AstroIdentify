# AstroIdentify

[![CI](https://github.com/Adrit-3001/AstroIdentify/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Adrit-3001/AstroIdentify/actions/workflows/ci.yml)

Give it an astronomy photo. It works out **where in the sky the photo points**, finds the
catalogued objects in it (nebulae, galaxies, clusters, stars), marks them on the image and
says how well the image supports each identification.

No coordinates or hints needed: it solves the position from the stars alone.

**Try it in your browser: [astroidentify.space](https://astroidentify.space).** Upload a JPEG, PNG or
FITS image of up to 64 MB. An analysis usually takes a few minutes; images are analysed one at a
time, so there can be a queue. Uploads and results are deleted 24 hours after the analysis ends
([privacy](https://astroidentify.space/privacy.html)).

## How it works

```text
image → detect stars → plate solve (Astrometry.net) → match Gaia DR3 stars
      → identify objects (SIMBAD) → grade the evidence → annotate / inspect
```

Evidence grades are transparent, rule-based support levels (strong, moderate, weak, ...), not
probabilities. Display stretches and annotations are for viewing only and never feed back
into the analysis.

## Install

Python 3.11+ is required.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

Plate solving needs a local [Astrometry.net](https://astrometry.net) install with index
files. Gaia and SIMBAD lookups need internet. The tests need neither.

## Use it

**One command for the whole pipeline.** Copy the example run file, edit the image path, run:

```bash
cp astroidentify.example.toml my-image.toml
astroidentify run my-image.toml --dry-run    # show what will run
astroidentify run my-image.toml
```

Results go to `outputs/`.

**Web interface on your own computer** (the same site as astroidentify.space):

```bash
astroidentify serve    # open http://127.0.0.1:8765/
```

**Single steps** (run `astroidentify <command> --help` for options):

| Command | What it does |
| --- | --- |
| `preprocess` | load and normalise the image |
| `detect` | find stars |
| `solve` | blind plate solve (WCS) |
| `catalog-match` | match detections to Gaia DR3 |
| `identify` | find catalogued objects in the field (SIMBAD) |
| `assess` | grade the evidence for each object |
| `inspect-object` | stretched close-up of one identified object |
| `annotate` | draw chosen objects/labels on the image |

## Project status

Milestones 1-6.1 are complete (preprocessing through object inspection), and the website has been
public since December 2026. Not started: ML verification
([design issue](https://github.com/Adrit-3001/AstroIdentify/issues/31)) and Solar System objects.

## Contributing

Contributions are welcome, and AI-agent-friendly. See [CONTRIBUTING.md](CONTRIBUTING.md) and
the [open issues](../../issues).

```bash
pytest                                  # offline tests
ruff check . && ruff format --check .
```

## More documentation

- [docs/DEPLOY.md](docs/DEPLOY.md): put the website on a public server with Docker and HTTPS,
  and keep it running.
- [docs/REFERENCE.md](docs/REFERENCE.md): the full per-milestone reference (outputs, options,
  methods, known limitations)
- [docs/prompts/](docs/prompts/): the original milestone specs
- [CLAUDE.md](CLAUDE.md): project rules and roadmap
