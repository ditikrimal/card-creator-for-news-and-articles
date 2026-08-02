# Deploying to Render

The repository contains everything Render needs. `render.yaml` describes the
service; `render-build.sh` is the build.

## Steps

1. Push the repository to GitHub.
2. In Render: **New → Blueprint**, pick the repository. Render reads
   `render.yaml` and creates the service — nothing to configure by hand.
3. Wait for the first build (2–4 minutes).
4. Open the service URL. `/api/health` should report `"status": "ok"`.

## Why there is no Docker in this path

Render's native runtimes are isolated per language: the Python runtime has no
`npm`. That has one consequence worth understanding, because it shapes the
whole setup — **the studio is built locally and committed to the repository**
(`frontend/dist`), and the build on Render is pure Python.

So after any change to the interface:

```bash
cd frontend && npm run build      # then commit frontend/dist
```

`render-build.sh` fails loudly if `frontend/dist/index.html` is missing rather
than letting a service start with an API and no interface, and `/api/health`
reports `"frontend": false` if it somehow happens anyway.

A `Dockerfile` is also present and builds both halves in one image. Render does
not use it while `render.yaml` says `runtime: python`; it is there for hosts
that prefer a container, and for `docker run` locally.

## What the build does

```
pip install -r backend/requirements.txt
check frontend/dist exists
python backend/scripts/build_fonts.py     # variable fonts -> static weights
python backend/scripts/verify_runtime.py  # 15 checks; non-zero exit fails the build
```

`verify_runtime.py` is the important one. It guards against a failure mode
nothing else catches: everything imports, the server starts, the health check
passes — and every thumbnail ships with Devanagari rendered as tofu boxes, or
with no masthead. It shapes real Nepali text and asserts no `.notdef` glyphs,
checks conjuncts actually form, confirms both brand logos exist, and renders all
five templates end to end. **A broken build fails instead of deploying.**

## What comes from where

| What | Source | Survives a restart? |
| --- | --- | --- |
| Fonts | generated at build from committed variable fonts | yes |
| Brand logos | committed (`backend/assets/brands/`) | yes |
| Templates | committed JSON | yes |
| The studio | committed (`frontend/dist`) | yes |
| **Uploaded photos** | written at runtime | **no** |
| **Advertisement banners** | written at runtime | **no** |
| **Ad library / asset index** | JSON in `backend/data/` | **no** |

### The free plan is ephemeral

Anything written at runtime is lost when the service restarts or redeploys, and
free services restart often. Day to day this is survivable — photos are usually
one-shot anyway — but a newsroom's saved banner library disappearing is
genuinely annoying.

**The fix, on a paid plan:** uncomment the `disk:` block in `render.yaml` and
add two environment variables:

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

`app/core/paths.py` already honours both. Build artefacts stay in the image and
only user media moves onto the disk.

### The free plan sleeps

A free web service spins down after about 15 minutes of inactivity, so the first
request after a quiet spell takes roughly a minute. Nothing in the app can avoid
this; a paid instance type is the only fix.

## Python version

Pinned to 3.14 by `.python-version`, matching the version the app was developed
and tested against. Every dependency has a prebuilt linux/amd64 wheel for 3.14,
so the build never has to compile anything.

## Resource notes

Free instances get 512 MB of RAM. The service runs a single uvicorn worker and
its caches are bounded (20k rasterised glyphs, 48 decoded source images, 8k
shaped strings), so steady-state usage sits well inside that. A 1080×1350 export
takes roughly 300–600 ms.

`--workers 1` is deliberate: a second worker would double the font and glyph
caches for no throughput gain on a single shared CPU.

## Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `PORT` | — | injected by Render |
| `NTS_DEBUG` | `1` | `0` in production; also disables template hot-reload |
| `NTS_CORS_ORIGINS` | dev origins | empty in production — API and studio share an origin |
| `NTS_MAX_UPLOAD_BYTES` | 12 MB | rejected before the bytes reach Pillow |
| `NTS_FRONTEND_DIST` | `../frontend/dist` | where the built studio lives |
| `NTS_MEDIA_DIR` | `backend/assets` | move uploads onto a persistent disk |
| `NTS_DATA_DIR` | `backend/data` | move the JSON store onto a persistent disk |

## Line endings

`.gitattributes` normalises the repository to LF. This matters more than it
looks: `render-build.sh` checked out with CRLF fails on Linux with
`/usr/bin/env: 'bash\r': No such file or directory`, which is a confusing way to
lose an afternoon.

## Verifying a deployment

```bash
curl -s https://<your-service>/api/health
```

Expect `"status": "ok"`, `"frontend": true`, and empty `problems`,
`missingFonts`, `missingBrandLogos` and `templateErrors`. Then open the studio,
type a Nepali headline, and check the **Export file** preview mode — it fetches
the real PNG, so if the text renders correctly there the whole stack is sound.

## Deploying somewhere else

The `Dockerfile` builds both halves and needs nothing committed:

```bash
docker build -t news-thumbnail-studio .
docker run -p 8000:8000 news-thumbnail-studio
```

It reads `$PORT` and serves the API and the studio on one origin, so Fly.io,
Railway, Cloud Run or a plain VPS all work the same way.
