# Status — start here

Last updated: **2 August 2026**

A snapshot of where the project stands, so a new session can pick it up without
re-deriving anything. For *why* things are built the way they are, read
[decisions.md](decisions.md). For traps that have already cost time, read
[gotchas.md](gotchas.md).

---

## Where things live

| | |
| --- | --- |
| Repository | https://github.com/ditikrimal/card-creator-for-news-and-articles (branch `main`) |
| Live site | https://news-thumbnail-studio.onrender.com |
| Host | Render, free plan, native **Python** runtime (not Docker), Singapore |
| Local | `.\dev.ps1` → API on :8000, studio on :5173 |

Working tree is clean at commit `d2f9f54`. 174 tests pass, ruff clean, both
halves build.

---

## ⚠ One thing is unfinished

**The live site serves a stale interface.** Everything works, but the UI is one
build behind.

What is happening: `/api/health` correctly reports `"commit": "d2f9f54"`, but
the served `index.html` still references `/assets/index-D9vf9Ery.js` — the
bundle from the *first* commit. The current bundle (`index-DMEJzUfs.js`) returns
404. Render's build workspace is holding files from an earlier deploy.

Ruled out already, so do not re-investigate:

- **Not the repository.** `origin/main` is internally consistent — its
  `index.html`, `assets/` and `.buildstamp` all agree.
- **Not Cloudflare.** Every response is `cf-cache-status: DYNAMIC`; nothing is
  edge-cached.

**The fix:** in the Render dashboard, **Manual Deploy → Clear build cache &
deploy**. A plain redeploy may reuse the same workspace.

**Impact while it persists:** cosmetic only. The app loads and every feature
works. That older bundle is missing the styled range sliders (they render as
browser-default blue) and slightly smaller brand-picker tiles.

### Verify the fix

```bash
curl -s https://news-thumbnail-studio.onrender.com/api/health
curl -s https://news-thumbnail-studio.onrender.com/ | grep -o '/assets/[^"]*'
```

Want: `"commit": "d2f9f54"` (or newer), `"problems": []`,
`"frontendMissingAssets": []`, and the bundle name matching
`git show HEAD:frontend/dist/index.html | grep assets`.

---

## What exists

A thumbnail studio for two Nepali newsrooms. Pick a brand, add a photo, type a
headline, download a PNG sized for Facebook / Instagram / YouTube / a website.

- **5 templates** (JSON, not code): editorial, full-background, split, breaking,
  sponsored
- **2 hardcoded brands**: Kantipur Health, News Vitto — logos and palettes both
  derived from supplied artwork
- **10 canvas presets** across 4 platforms
- Bikram Sambat date, pre-filled and editable
- Advertisement library: upload, select, pin, delete, clear history
- Advanced options panel for per-post overrides
- Mobile: a live floating thumbnail that shrinks while you work

Everything asked for across the three build phases is implemented. There is no
known outstanding feature work.

---

## Running it locally

```powershell
.\dev.ps1              # sets up on first run, then starts both servers
```

By hand:

```bash
cd backend
python -m venv .venv
.venv/Scripts/pip install -r requirements-dev.txt
python scripts/build_fonts.py      # once — fonts are generated, not committed
.venv/Scripts/python -m uvicorn app.main:app --reload --port 8000

cd frontend && npm install && npm run dev
```

Checks:

```bash
cd backend
.venv/Scripts/python -m pytest tests -q            # 174 tests
.venv/Scripts/python scripts/verify_runtime.py     # 15 checks: fonts, shaping, render
.venv/Scripts/python scripts/render_samples.py     # sample PNGs to eyeball
.venv/Scripts/python scripts/check_parity.py       # preview vs export (both servers up)
```

`check_parity.py` takes `NTS_WEB` / `NTS_API` so it can run against a throwaway
pair of servers.

---

## The rule that is easy to break

**After any change to the interface, rebuild and commit `frontend/dist`.**

```bash
cd frontend && npm run build     # then commit frontend/dist
```

Render's Python runtime has no Node, so the built studio has to arrive with the
repository. `npm run build` stamps `dist/.buildstamp` with a fingerprint of the
sources; the Render build recomputes it and **fails** if they disagree. So
forgetting is caught — but it fails the deploy, so do it before pushing.

---

## Environment

Python **3.14** (pinned by `.python-version`, matches Render's default), Node 24
locally. Every dependency has a prebuilt linux/amd64 wheel for 3.14, so the
Render build never compiles anything.

---

## If you want to change something

| Task | Where |
| --- | --- |
| Add or edit a template | `backend/app/templates/definitions/*.json` — see [templates.md](templates.md) |
| Add or change a brand | `backend/app/branding/presets.py` + a logo in `backend/assets/brands/` |
| Change a canvas size | `backend/app/rendering/presets.py` |
| Change layout behaviour | `backend/app/rendering/layout.py` — the only place that decides positions |
| Change deployment | `render.yaml`, `render-build.sh` — see [deployment.md](deployment.md) |

After touching rendering, run `check_parity.py`. It is the guard that the
preview and the export have not drifted apart.
