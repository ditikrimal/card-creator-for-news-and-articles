# News Thumbnail Studio

A thumbnail tool for Nepali newsrooms. Pick a brand, add a photo, type a
headline, download a PNG sized for Facebook, Instagram, YouTube or your site.

![The studio with a demo headline](docs/screenshots/studio.png)

It is built around one rule: **the operator makes content decisions, the
application makes design decisions.** The main panel has no colour picker and no
font menu, because neither is content and each is a chance to publish a worse
thumbnail. When a particular post genuinely needs one, it is behind Advanced
options.

> **Picking this up after a break?** Read
> **[docs/STATUS.md](docs/STATUS.md)** first — where things stand, what is
> deployed, and the one item still open. Then
> [docs/decisions.md](docs/decisions.md) for why the architecture is shaped the
> way it is, and [docs/gotchas.md](docs/gotchas.md) for traps that have already
> cost a day.

---

| Split layout | Full background |
|---|---|
| ![Split layout](docs/screenshots/split-layout.png) | ![Full background](docs/screenshots/full-background.png) |

The photo and headline in these screenshots are demo content.

## The one idea worth knowing

The brief asked for a live browser preview *and* a server-side Pillow export
that are identical. Those are two different rasterisers, so the usual outcome is
two layout implementations that quietly drift apart.

This app has **one layout engine**, in Python. It turns a design into a
**render plan** — a flat display list of typed draw operations with every
decision already resolved:

```
DesignSpec + Template + Brand
            │
            ▼
   layout engine  (app/rendering/layout.py)
            │
            ▼
      RenderPlan                     ← line breaks, font sizes, crop
       ╱        ╲                       rectangles, colours, positions
      ▼          ▼
 canvas         Pillow
 (preview)      (export PNG)
```

Both renderers are dumb replayers. Neither is allowed to make a layout
decision, so a headline cannot wrap differently in the preview than in the
export — neither renderer knows how to wrap.

**This is tested, not assumed.** `backend/scripts/check_parity.py` screenshots
the real browser renderer at full resolution and diffs it against the Pillow
export:

```
case                      mean    p99   max  over tol   verdict
editorial                 1.48     41   189     0.92%   ok
full-background           1.28     28   187     0.52%   ok
split                     1.49     26   232     0.57%   ok
breaking                  1.29     32   180     0.67%   ok
sponsored                 1.55     27   220     0.57%   ok
news-vitto                1.28     30   190     0.74%   ok
with-ad                   3.01     78   226     1.96%   ok
```

`mean` is the average per-channel difference out of 255 — under 1% everywhere.
The residual is glyph anti-aliasing: in the diff images every glyph appears as a
thin *hollow outline*, the signature of identical placement. Real divergence
would show as a solid double-image.

The studio also has an **Export file** preview mode that fetches the actual PNG
from the server, so the claim can be checked rather than believed.

## Nepali text

Pillow's wheels ship without libraqm, so `ImageDraw.text` cannot shape complex
scripts: Devanagari conjuncts, matras and reph come out as a broken
left-to-right run of glyphs. Since Nepali headlines are the entire point, text
is shaped with **HarfBuzz** (`uharfbuzz`) and rasterised glyph-by-glyph with
**FreeType** (`freetype-py`) instead. That is also what the browser does, which
is a second reason the two renderers agree.

Shaping happens in em units, unhinted, so advances scale exactly linearly with
font size. That makes auto-fit a binary search over sizes with no re-shaping — a
headline fits in about 0.6 ms.

## The Bikram Sambat date

The date field is pre-filled with today's Nepali date and stays editable for
back-dated or scheduled stories. The BS calendar is not arithmetic — month
lengths are published per year — so `app/core/nepali_date.py` carries a lookup
table for BS 1975–2100, verified against eight published Nepali New Year dates
in the test suite. A silently wrong table would put the wrong date on every
thumbnail a newsroom publishes, so it is checked rather than trusted.

## Sizes and platforms

One design, ten canvases: Facebook feed / square / link, Instagram feed / square
/ story, YouTube thumbnail / community, Website Open Graph / banner. Templates
are authored once against 1080x1350 and re-flow into the rest, because fixed
heights are read as proportions of the canvas they were drawn for and each
preset carries its own type scale. A portrait editorial layout becomes a
legible 16:9 YouTube thumbnail without a second template.

## Advanced options

Collapsed by default, and it reports how many things have been changed so it
reads as an escape hatch rather than as work to be done. Accent, text,
background, secondary-text and line colours; photo brightness, colour strength,
corner rounding, black-and-white and the text scrim; advertisement label and
height. Every control starts at "whatever the template says" and one button puts
them all back -- without that, an accidental override becomes a mystery three
posts later.

## Typography

- **Auto font scaling** — binary search for the largest size that fits.
- **Line balancing** — a dynamic program picks the split that minimises squared
  slack, so a three-line headline never ends on an orphaned word.
- **Balance headroom** — at the very largest size there is often only one legal
  way to break the text, and it tends to be lopsided. The fitter trades up to
  7% of size for a materially more even block, the way a typesetter would.
- **Overflow prevention** — text that cannot fit is shrunk, then hard-wrapped at
  safe cluster boundaries (never mid-conjunct), then ellipsised.
- **Dynamic spacing** — if fixed content still overflows, the layout re-runs at
  tighter densities, trimming whitespace before type.
- Tracking is suppressed on Devanagari, where letter-spacing pulls conjuncts
  apart.

The studio shows a **headline length meter** — green, amber, red — driven by
the size the engine actually settled on, not by a character count guessed in the
browser. It reports headline *length*, so it stays put when the operator
deliberately picks a smaller size.

**Headline size** (Large / Medium / Small) scales the size the fitter landed on
rather than the ceiling it was allowed. A headline is usually limited by width,
so lowering the ceiling would often do nothing at all — and a control that does
nothing is worse than no control.

## Brands

Two hardcoded newsrooms: **Kantipur Health** and **News Vitto**. Switching one
control changes the masthead, the accent colour, the footer website and every
template's palette at once. Both palettes are sampled from the supplied
artwork -- Kantipur red `#D1010D` / blue `#023FB2`, News Vitto red `#EE1C25` /
blue `#1E66B2`. Logos live in `backend/assets/brands/` and are committed,
because brand identity is code and the hosting filesystem is not durable.

Making the supplied artwork usable took two different techniques, both in
`scripts/build_brands.py`:

* Kantipur's wordmark was painted on **opaque white**, so the white is converted
  back into alpha (`observed = colour*a + 255*(1-a)`).
* News Vitto's mark sits on a **cream disc**, which that approach would dissolve.
  Its background is removed by flood-filling inward from the corners instead, so
  only background actually connected to the edge is knocked out.

Both are drawn for white paper, so on dark templates they sit on a white plate,
and the date sits on a pill in the brand's own red -- overlaid on a photo,
neither would be readable otherwise.

## Advertisements

File-based: banners in `assets/ads/`, metadata in one JSON document. Upload,
select, delete, pin, and clear history. **Pinned banners sort to the front and
survive "clear history"** — they are the ones a newsroom runs every week.

The advertisement is not part of any template. It is grafted onto the
template's root at compose time, so every template supports every position
without being edited. It consumes real layout space — the hero photo shrinks to
make room — which is what stops it looking pasted on. The strip height is
derived from the banner's aspect ratio so the creative fills the width and is
**never cropped**; the sponsored template raises the ceiling for a larger unit.

---

## Running it

Requirements: Python 3.12+ and Node 20+.

```powershell
.\dev.ps1          # first run also does setup; then http://localhost:5173
```

Or by hand:

```bash
cd backend
python -m venv .venv
.venv/Scripts/pip install -r requirements-dev.txt   # Linux/macOS: .venv/bin/pip

python scripts/build_fonts.py     # once: instance static font weights
python scripts/build_brands.py    # once: prepare brand logos (already committed)
python scripts/seed_demo.py       # optional: demo media

.venv/Scripts/python -m uvicorn app.main:app --reload --port 8000
```

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173, proxies /api to :8000
```

### Checks

```bash
cd backend
.venv/Scripts/python -m pytest tests -q          # 165 tests
.venv/Scripts/python scripts/verify_runtime.py   # fonts, shaping, brands, render
.venv/Scripts/python scripts/render_samples.py   # sample PNGs to eyeball
.venv/Scripts/python scripts/check_parity.py     # preview vs export (both servers up)
```

`check_parity.py` takes `NTS_WEB` / `NTS_API` so it can run against a throwaway
pair of servers. Pointing the browser at a stale backend measures version skew,
not renderer divergence.

## Deploying

See **[docs/deployment.md](docs/deployment.md)**. Short version: push to GitHub,
then in Render choose **New → Blueprint** and pick the repository — `render.yaml`
configures everything.

It runs on Render's native Python runtime, not Docker. Render's runtimes are
isolated per language, so there is no `npm` at build time, which means **the
studio is built locally and committed** (`frontend/dist`). After changing the
interface, run `npm run build` in `frontend/` and commit the result. The build
script fails loudly if that step was forgotten rather than starting a service
with an API and no interface.

The build also refuses to finish if Devanagari cannot shape, a brand logo is
missing, or any template fails to render — failures a health check would happily
report as "ok" while every thumbnail shipped broken.

**On the free plan the filesystem is ephemeral.** Fonts, brand logos, templates
and the studio all come from the repository, so those always survive. Photos and
banners uploaded through the studio do not — they are lost on restart or
redeploy. That is a platform limit, not a bug; the deployment doc shows the two
environment variables that fix it with a disk on a paid plan.

A `Dockerfile` is included too, for hosts that prefer a container.

## Project structure

```
backend/
  app/
    api/                  FastAPI routers
    branding/presets.py   the two hardcoded newsrooms
    core/
      nepali_date.py      Bikram Sambat calendar
      paths.py            build artefacts vs relocatable media
      storage.py          JSON document store
    models/               design, brand, assets, render plan
    rendering/
      fonts.py            FreeType faces + HarfBuzz fonts
      text.py             shaping, measuring, wrapping, auto-fit
      layout.py           THE layout engine -> RenderPlan
      compose.py          template + design + brand + ads -> RenderPlan
      pillow_renderer.py  RenderPlan -> PNG
      images.py           cover-fit, focal point, adjustments
      colors.py           colour tokens (@accent, @ink/40, @brand.primary)
    templates/
      definitions/*.json  the five templates -- data, not code
  assets/
    brands/               committed logos
    fonts/_src/           variable-font originals
  scripts/                build_fonts, build_brands, seed_demo,
                          render_samples, check_parity, verify_runtime
  tests/

frontend/
  src/
    api/                  typed client + the RenderPlan contract
    preview/
      planRenderer.ts     the browser twin of pillow_renderer.py
      PreviewStage.tsx    Konva stage, safe-area guides, focal reticle
      FeedPreview.tsx     the thumbnail at true mobile-feed width
      ExportPreview.tsx   the actual PNG, fetched from the server
    steps/Steps.tsx       the six numbered steps
    steps/Advanced.tsx    the collapsed override panel
    components/ui.tsx     shared controls
    store.ts              app state, debounced plan fetching
```

## Templates are data

Adding a layout means dropping a JSON file into
`backend/app/templates/definitions/`. No Python, no frontend, no rebuild — the
registry hot-reloads in development. See **[docs/templates.md](docs/templates.md)**.

## Interface notes

The control panel is light with large type; the canvas sits on a neutral dark
stage, because you cannot judge a thumbnail's contrast against a white page.
The panel is a numbered list of six steps, and every control clears a 44px touch
target. Below `lg` it collapses to one column with a sticky Preview / Download
bar.

Worth finding: **Focal point** (click the photo to choose what stays in frame),
**In feed** (true mobile width — where the thumbnail actually has to be
legible), **Export file** (the real PNG, fetched from the server), and
**Zoom 1:1**.

## Fonts

Noto Sans Devanagari, Noto Serif Devanagari and Inter, all SIL Open Font
License 1.1. Licence texts are in `backend/assets/fonts/_src/`. The Bikram
Sambat table originates from the MIT-licensed `nepali-datetime` package.
