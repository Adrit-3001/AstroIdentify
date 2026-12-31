# Contributing to AstroIdentify

Thanks for helping! AstroIdentify takes an astronomy image and works out where it points and what is in it. Contributions of any size are welcome: bug fixes, tests, docs, new features.

## 1. Pick an issue

- Browse the [open issues](../../issues). Look for `good first issue` or `help wanted`.
- Comment on the issue ("I'll take this") so two people don't do the same work.
- Want to do something that has no issue? Open one first and describe it briefly.

## 2. Get the code

Either way works:

- **Fork** the repo on GitHub, then clone your fork, **or**
- if you have write access, clone the repo and create a **branch**: `git checkout -b fix-123-short-description`

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

Python 3.11+ is required. Plate solving needs [Astrometry.net](https://astrometry.net) but the tests do not.

## 3. Make your change

- Keep the change focused: one issue per pull request.
- Add or update tests for what you changed (`tests/`).
- Update the docs (`docs/REFERENCE.md`, and the README if the basics change) if behaviour or options change.
- **Tests must work offline.** Do not make normal tests call Gaia, SIMBAD or any network. Live tests are opt-in via environment variables (see the Development section of `docs/REFERENCE.md`).

Before you push, run:

```bash
pytest
ruff check . && ruff format .
```

Both must pass.

If you changed the landing page, also run its [motion tests](web/README.md#debug-and-test). If you
changed how the site is served, try it with Docker ([docs/DEPLOY.md](docs/DEPLOY.md)).

## 4. Open a pull request

- Open the PR against `main`.
- Write what you changed and why, in a few lines.
- **Link the issue** in the description so it closes automatically when merged: `Closes #123`
- If the change affects results on a real image, mention which image/field you tried.

All pull requests must pass the GitHub Actions CI checks before merging.

A maintainer will review it. Small follow-up changes are normal.

Merging doesn't change the live site: the maintainer updates the server separately.

## Project rules (important)

These come from [`CLAUDE.md`](CLAUDE.md), read it if you're touching the pipeline:

- **Scientific results come first.** Don't change detection, plate solving, catalogue matching or evidence grading in ways that fake or hard-code results. No object-specific special cases (for example, don't hard-code the size of one nebula).
- **Display and analysis stay separate.** Stretched or annotated images are for viewing only and must never feed back into the scientific stages.
- **Don't silently guess.** If something is unknown or unreliable, report that explicitly instead of inventing a value.
- Work is organised in milestones (see the roadmap in `CLAUDE.md`). Don't start a future milestone unless an issue asks for it.

## Using an AI agent?

Welcome. Give it this file and `CLAUDE.md` and tell it which issue to work on. Then check that:

1. it ran `pytest` and `ruff` and both pass;
2. it did not add network calls to normal tests;
3. it changed only what the issue asks for;
4. the PR description links the issue (`Closes #N`).

You are responsible for what you submit, so read the diff before opening the PR.

## Repo layout

```text
src/astroidentify/   the package (one sub-package per pipeline stage)
tests/               offline tests, mirrors src/
scripts/             one-off diagnostic scripts
web/                 the website's pages (live at https://astroidentify.space)
deploy/              files for running the site on a server (see docs/DEPLOY.md)
docs/prompts/        original milestone specs (history, optional reading)
astroidentify.example.toml   example run file
```

Questions? Open an issue or comment on the one you're working on.
