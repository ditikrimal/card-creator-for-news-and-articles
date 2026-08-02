# Decisions

Why the project is built the way it is. Each of these looks arbitrary from the
outside and has a reason behind it — the point of writing them down is so a
later session does not "tidy up" something load-bearing.

---

## One layout engine, two dumb renderers

**Decision.** All layout happens once, in Python, producing a **render plan** —
a flat display list of typed draw operations with every decision already
resolved (line breaks, font sizes, crop rectangles, colours, positions). The
browser canvas and Pillow both replay that plan. Neither is allowed to make a
layout decision.

**Why.** The brief asked for a live preview and a server-side export that are
identical. Those are two different rasterisers; the usual outcome is two layout
implementations that quietly drift. Here a headline *cannot* wrap differently in
the two, because neither renderer knows how to wrap.

**Don't.** Add "just a small adjustment" to `planRenderer.ts` or
`pillow_renderer.py`. The moment either one nudges a position, the guarantee is
gone. Put it in `layout.py`.

**Verified by** `scripts/check_parity.py`, which screenshots the real browser
renderer and diffs it against the Pillow output. Mean difference sits around
1–3 per channel out of 255. In the diff images every glyph appears as a thin
*hollow outline* — the signature of identical placement. Solid double-images
would mean real divergence.

---

## Text is shaped with HarfBuzz, not Pillow

**Decision.** Devanagari is shaped with `uharfbuzz` and rasterised glyph by
glyph with `freetype-py`, rather than using `ImageDraw.text`.

**Why.** Pillow's wheels ship without libraqm, so `ImageDraw.text` cannot shape
complex scripts — conjuncts, matras and reph come out as a broken left-to-right
run of glyphs. Nepali headlines are the entire point of the tool.

**Side benefit.** Shaping happens in em units, unhinted, so advances scale
exactly linearly with font size. That makes auto-fit a binary search over sizes
with no re-shaping: a headline fits in about 0.6 ms.

**Don't.** Replace it with `ImageDraw.text` because it looks simpler. It will
appear to work in English and silently break every Nepali post.

---

## The operator makes content decisions; the app makes design decisions

**Decision.** The main panel has six numbered steps and no colour picker, font
menu or spacing control. Those live behind **Advanced options**, collapsed, with
every control defaulting to "whatever the template says" and one button to reset
them all.

**Why.** The user is a newsroom operator publishing several posts a day, not a
designer. Every exposed design control is a chance to publish a worse thumbnail.
But templates do occasionally get a particular post wrong, so there is a way
out — just not on the main path.

---

## Brands are hardcoded, and their logos are committed

**Decision.** Two presets in `app/branding/presets.py`. No brand editor. Logos
live in `backend/assets/brands/` and are committed to the repository.

**Why.** A newsroom's masthead and colours are not something to get wrong at
6am. And the hosting filesystem is ephemeral — anything uploaded at runtime
disappears on restart, so a masthead cannot be user-uploaded state.

**Palettes are sampled from the artwork**, not invented: Kantipur red `#D1010D`
/ blue `#023FB2`; News Vitto red `#EE1C25` / blue `#1E66B2`.

---

## Two different background-removal techniques for two logos

**Decision.** `scripts/build_brands.py` handles the two supplied logos
differently.

- **Kantipur** was painted on **opaque white**, so the white is converted back
  into alpha: a pixel on white is `observed = colour·a + 255·(1-a)`, and the
  darkest channel gives `a` directly.
- **News Vitto**'s mark sits on a **cream disc**, which that approach would
  dissolve. Its background is removed by flood-filling inward from the corners,
  so only background actually connected to the edge is knocked out.

**Don't.** Unify them. Applying the Kantipur method to News Vitto eats the disc.

---

## Wordmarks sit on a white plate, and the date on a coloured pill

**Decision.** On dark templates the logo is drawn on a white chip, and the date
on a pill in the brand's own red.

**Why.** Both logos are drawn for white paper; composited straight onto a dark
photo their darker elements lose contrast. Print and broadcast solve the same
problem the same way. The date is overlaid on a photo and would be unreadable
without its own background.

---

## Vertical dimensions are proportions, not pixels

**Decision.** A template's fixed heights and `min_height` values are multiplied
by `canvas height / 1350`. Type sizes additionally get the preset's own
`type_scale`.

**Why.** Templates are authored against 1080×1350. A literal `min_height: 740`
for the hero is taller than an entire 720px YouTube thumbnail. This is what lets
one portrait template re-flow into ten canvases across four platforms.

---

## The headline size control scales the *result*, not the ceiling

**Decision.** Large / Medium / Small multiplies the size the fitter actually
landed on, then re-fits.

**Why.** The first attempt scaled the template's maximum size and did nothing at
all — a headline is usually limited by width, not by the ceiling. A control that
appears to do nothing is worse than no control.

**Related.** The green/amber/red meter deliberately ignores this setting. It
reports headline *length*, so it does not turn amber because the operator chose
a smaller size on purpose.

---

## The studio is built locally and committed

**Decision.** `frontend/dist` is in the repository, and the Render build is pure
Python.

**Why.** Render's native runtimes are isolated per language — there is no `npm`
in the Python runtime. Docker would avoid this, but the deployment was
deliberately kept off Docker.

**Guard.** `npm run build` writes `dist/.buildstamp`, a fingerprint of the
sources that produced the build; the Render build recomputes it and fails on a
mismatch. Both sides hash *bytes* rather than decoded text, because `src/`
contains an image asset that Node decodes lossily and Python refuses to decode
at all — and both normalise CRLF, since the repository stores LF while a Windows
working tree does not.

This guard exists because the mistake was made during setup: a component was
changed, committed, and would have deployed the previous interface with no error
anywhere.

---

## The build fails rather than deploying something broken

**Decision.** `scripts/verify_runtime.py` runs during the Render build and exits
non-zero on any problem. `/api/health` re-checks the same things at runtime.

**Why.** The failure mode it guards against is specific and nasty: everything
imports, the server starts, the health check passes — and every thumbnail ships
with Devanagari rendered as tofu boxes, or with no masthead. That is a *content*
failure, so nothing else catches it. It shapes real Nepali text and asserts no
`.notdef` glyphs, checks conjuncts form, confirms both brand logos exist, and
renders all five templates end to end.

---

## Single uvicorn worker

**Decision.** `--workers 1`.

**Why.** A second worker would duplicate the font and glyph caches (20k
rasterised glyphs, 48 decoded images, 8k shaped strings) for no throughput gain
on a single shared CPU, on a 512 MB free instance.
