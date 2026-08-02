# Gotchas

Traps already hit during this project, each of which cost real time. Written
down so nobody pays for them twice.

---

## Deployment

### A stale Render workspace serves a mismatched shell

**Symptom.** `/api/health` reports the right commit, but the served
`index.html` references a different asset filename than the repository. In the
worst case it would reference a bundle that is *not* on disk, and the browser
would 404 the script and show a white page with nothing in any log.

**Cause.** Render's build workspace is not always a clean checkout — files from
an earlier deploy can linger, so `index.html` and `assets/` disagree.

**Fix.** **Manual Deploy → Clear build cache & deploy.** A plain redeploy may
reuse the same workspace.

**First, check whether it actually matters.** A differing *filename* is not a
differing *build*. Compare content before raising the alarm:

```bash
curl -s <url>/assets/<live-bundle>.js -o /tmp/live.js
cmp /tmp/live.js frontend/dist/assets/<repo-bundle>.js
```

This happened once here and the bundles turned out byte-identical — the
mismatched name was cosmetic and the deployment was correct.

**Before investigating, rule these out with one command each:**

```bash
git show origin/main:frontend/dist/index.html | grep assets   # repo consistent?
curl -sD- -o/dev/null <url>/ | grep cf-cache-status            # DYNAMIC = not CDN
curl -s <url>/api/health | grep commit                         # which commit is live
```

This happened once on this project; see [STATUS.md](STATUS.md) for the
resolution.

### Shell scripts must be LF

`render-build.sh` checked out with CRLF fails on Linux with
`/usr/bin/env: 'bash\r': No such file or directory`, which reads like a missing
interpreter rather than a line-ending problem. `.gitattributes` normalises the
repository to LF. Do not remove it.

### Render's Python runtime has no Node

Runtimes are isolated per language. `npm` is not available in a Python service's
build. This is why `frontend/dist` is committed.

### The free plan sleeps and forgets

- Spins down after ~15 minutes idle; the next request takes roughly a minute.
- The filesystem is ephemeral. Fonts, brand logos, templates and the studio come
  from the repository and always survive. **Uploaded photos and advertisement
  banners do not** — they are lost on every restart. `NTS_MEDIA_DIR` /
  `NTS_DATA_DIR` move them onto a disk on a paid plan.

---

## Local development

### `uvicorn --reload` can wedge on Windows

It detected changes, printed `Reloading...`, and then stopped serving new code.
The supervisor died while its worker inherited the listening socket, so the port
kept answering **stale code** under a PID that no longer existed —
`taskkill` said "process not found" while `netstat` showed it listening and
returning 200.

**Finding the orphan:** the reload worker has a different command line
(`multiprocessing.spawn`), so filtering processes by `--port 8000` misses it.

```powershell
Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
  Select-Object ProcessId, ParentProcessId, CommandLine
```

The backend is now started without `--reload` for this reason. Restart it
manually after backend changes.

### A stale server makes the parity check lie

`check_parity.py` once reported six templates "DIVERGED". Nothing was wrong with
the renderers — the browser was hitting a backend running older code while
Pillow ran current code. **It was measuring version skew, not divergence.**

Pass `NTS_WEB` / `NTS_API` to point it at a matched pair, and restart the
backend first.

### The terminal mangles Devanagari

Passing Nepali text through `curl -d '...'` in Git Bash turns it into `????`,
and the render faithfully reproduces the question marks. This looks exactly like
a font bug and is not one.

Send the payload from Python instead:

```python
urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), ...)
```

Set `PYTHONIOENCODING=utf-8` when printing Nepali from a script.

---

## Git

### Approximating `.gitignore` by hand gets it wrong

A simulated "what would git track" filter using `fnmatch` produced a false
failure, because **`fnmatch`'s `*` matches `/`** while gitignore's does not — it
wrongly excluded the variable-font sources.

Use git as the ground truth:

```bash
git archive HEAD | tar -x -C /some/clean/dir     # exactly what a deploy sees
git check-ignore -v <path>                       # why is this ignored?
```

### The Vite scaffold ships its own `.gitignore`

`frontend/.gitignore` contains `dist`, which silently overrode the root
`.gitignore` and would have left the interface out of the repository entirely.
Both files had to be edited.

### GitHub's "create a new repository" snippet is for an empty folder

Running it against an existing repository appends a stray heading to the README
and stacks a redundant "first commit" on top of real history. Only
`git remote add` and `git push` are needed.

---

## Rendering

### Tracking breaks Devanagari

Letter-spacing pulls conjuncts apart and reads as broken text. `layout.py`
suppresses tracking automatically for complex scripts — a template can request
it and it will simply be ignored where it would do harm.

### A contain-fitted image must shrink its box

A square logo offered a wide slot was being centred in it, leaving a gap to its
left. Rows now use the width an image actually resolved rather than the declared
box. Related: `measure()` must not stamp the declared height back over an
image's box, or the brand's `logo_scale` is silently discarded.

### Windows file locks during tests

`shutil.rmtree` on `frontend/dist` while a FastAPI app has `StaticFiles` mounted
on it leaves the directory in a half-renamed state. If `dist` goes missing,
`npm run build` regenerates it exactly — the build is deterministic.
