# Deploying to Render

The repository contains everything Render needs: `render.yaml` describes the
service, `Dockerfile` builds it.

## Steps

1. Push the repository to GitHub.
2. In Render: **New → Blueprint**, pick the repository. Render reads
   `render.yaml` and creates the service — nothing to configure by hand.
3. Wait for the first build (5–8 minutes; later builds are faster thanks to
   layer caching).
4. Open the service URL. `\/api/health` should report `"status": "ok"`.

## What the build does

The `Dockerfile` has two stages so a single image carries both halves of the
app:

| Stage | Does |
| --- | --- |
| `web` (node:22-slim) | `npm ci` and `npm run build` → the static studio |
| `runtime` (python:3.12-slim) | installs Python deps, copies the backend and the built studio |

Then, still inside the build:

```
python scripts/build_fonts.py     # variable fonts -> static weights
python scripts/verify_runtime.py  # 15 checks; non-zero exit fails the build
```

`verify_runtime.py` is the important one. It guards against a failure mode that
nothing else catches: everything imports, the server starts, the health check
passes — and every thumbnail ships with Devanagari rendered as tofu boxes, or
with no masthead. It shapes real Nepali text and asserts no `.notdef` glyphs,
checks conjuncts actually form, confirms both brand logos exist, and renders all
five templates end to end. **A broken image fails the build instead of
deploying.**

At runtime, `/api/health` re-checks fonts, brand logos and template parsing and
reports `"status": "degraded"` with a `problems` list if anything is missing.
Render's health check watches that path.

## Free plan: two things to know

### The filesystem is ephemeral

Anything written at runtime is lost when the service restarts or redeploys —
and free services restart often.

| What | Survives? | Why |
| --- | --- | --- |
| Fonts | Yes | generated during the image build |
| Brand logos | Yes | committed to the repository |
| Templates | Yes | committed to the repository |
| **Uploaded photos** | **No** | written to `assets/uploads/` at runtime |
| **Advertisement banners** | **No** | written to `assets/ads/` at runtime |
| **The ad library / asset index** | **No** | JSON in `backend/data/` |

For day-to-day use this is survivable — photos are usually one-shot anyway —
but a newsroom's saved banner library disappearing is genuinely annoying.

**The fix, on a paid plan:** uncomment the `disk:` block in `render.yaml` and
set two environment variables so the writable state lives on the volume:

```yaml
disk:
  name: studio-media
  mountPath: /data
  sizeGB: 1

envVars:
  - key: NTS_MEDIA_DIR
    value: /data/media
  - key: NTS_DATA_DIR
    value: /data/documents
```

`app/core/paths.py` already honours both. Nothing else changes: build artefacts
stay in the image, and only user media moves onto the disk.

### The service sleeps

A free web service spins down after about 15 minutes of inactivity, so the
first request after a quiet spell takes roughly a minute while the container
starts. Subsequent requests are normal. Nothing in the app can avoid this; a
paid instance type is the only fix.

## Resource notes

Free instances get 512 MB of RAM. The app runs a single uvicorn worker and its
caches are bounded (20k rasterised glyphs, 48 decoded source images, 8k shaped
strings), so steady-state usage sits well inside that. A 1080×1350 export takes
roughly 300–600 ms.

`--workers 1` is deliberate: a second worker would double the font and glyph
caches for no throughput gain on a single shared CPU.

## Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `PORT` | `8000` | injected by Render |
| `NTS_DEBUG` | `1` | `0` in production; also disables template hot-reload |
| `NTS_CORS_ORIGINS` | dev origins | empty in production — the API and studio are one origin |
| `NTS_MAX_UPLOAD_BYTES` | 12 MB | rejected before the bytes reach Pillow |
| `NTS_FRONTEND_DIST` | `../frontend/dist` | where the built studio lives |
| `NTS_MEDIA_DIR` | `backend/assets` | move uploads onto a persistent disk |
| `NTS_DATA_DIR` | `backend/data` | move the JSON store onto a persistent disk |

## Deploying somewhere else

The image is a plain Docker container with no Render-specific code — it reads
`$PORT` and serves both the API and the studio on one origin. Fly.io, Railway,
Cloud Run or a VPS all work the same way:

```bash
docker build -t news-thumbnail-studio .
docker run -p 8000:8000 news-thumbnail-studio
```

## Verifying a deployment

```bash
curl -s https://<your-service>/api/health
```

Expect `"status": "ok"` and empty `problems`, `missingFonts`,
`missingBrandLogos` and `templateErrors`. Then open the studio, type a Nepali
headline, and check the **Export file** preview mode — it fetches the real PNG,
so if the text renders correctly there, the whole rendering stack is sound.
