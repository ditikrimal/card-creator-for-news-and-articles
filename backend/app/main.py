"""FastAPI application entry point."""

from __future__ import annotations

import logging
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api import routes_assets, routes_render, routes_studio
from .branding import presets as brands
from .config import settings
from .core.paths import ensure_directories
from .rendering.fonts import get_registry
from .templates.registry import get_template_registry

logger = logging.getLogger("nts")


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_directories()
    # Fail loudly at startup rather than on the first render if the fonts or
    # templates are missing -- both are build steps people forget.
    registry = get_registry()
    templates = get_template_registry()
    missing = registry.missing_files() + brands.missing_logos()
    if missing:
        logger.warning("startup: missing build artefacts: %s", ", ".join(missing[:8]))
    logger.info(
        "ready: %d font families, %d templates, %d brands",
        len(registry.families),
        len(templates.list()),
        len(brands.PRESETS),
    )
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.version,
    lifespan=lifespan,
    description=(
        "Template-based editorial thumbnail studio. The layout engine produces a "
        "render plan that the browser previews and Pillow exports, so the preview "
        "and the PNG cannot drift apart."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition", "X-Render-Width", "X-Render-Height"],
)

app.include_router(routes_studio.router)
app.include_router(routes_assets.router)
app.include_router(routes_render.router)


@app.get("/api/health", tags=["meta"])
def health() -> dict:
    """Liveness plus a real readiness check.

    Fonts and brand logos are build artefacts that a deployment can silently
    ship without, and the failure only shows up as an ugly thumbnail. Checking
    them here means a bad deploy is visible from the platform health check
    rather than from a reader's news feed.
    """
    registry = get_registry()
    templates = get_template_registry()

    missing_fonts = registry.missing_files()
    missing_logos = brands.missing_logos()
    template_errors = list(getattr(templates, "errors", []))

    problems = []
    if missing_fonts:
        problems.append(f"{len(missing_fonts)} font file(s) missing")
    if missing_logos:
        problems.append(f"brand logo missing: {', '.join(missing_logos)}")
    if template_errors:
        problems.append(f"{len(template_errors)} template(s) failed to parse")
    if not FRONTEND_MOUNTED:
        problems.append("the built studio is missing; only the API is being served")
    if FRONTEND_MISSING_ASSETS:
        problems.append(
            f"the studio shell references {len(FRONTEND_MISSING_ASSETS)} missing "
            "bundle(s); the page will not load. Redeploy with the build cache cleared."
        )

    return {
        "status": "ok" if not problems else "degraded",
        "version": settings.version,
        "templates": len(templates.list()),
        "brands": len(brands.PRESETS),
        "fontFamilies": len(registry.families),
        "frontend": FRONTEND_MOUNTED,
        "frontendMissingAssets": FRONTEND_MISSING_ASSETS,
        # Which commit is actually running. Render injects this; without it,
        # "is my change live?" takes a forensic session to answer.
        "commit": (os.getenv("RENDER_GIT_COMMIT") or "")[:7],
        "problems": problems,
        "missingFonts": missing_fonts[:10],
        "missingBrandLogos": missing_logos,
        "templateErrors": template_errors,
    }


#: Set once the built studio has been found and mounted. Reported by /api/health
#: because a service that serves the API but no interface looks healthy from
#: every angle except a browser.
FRONTEND_MOUNTED = False

#: Bundles referenced by index.html that are not actually on disk. A deploy that
#: leaves these mismatched serves a white page with nothing in any log to
#: explain it -- the browser 404s on the script and stops. Checking at startup
#: turns that into a plain sentence in the health response.
FRONTEND_MISSING_ASSETS: list[str] = []


def _mount_frontend() -> None:
    """Serve the built SPA when it exists, so one process runs the whole app."""
    global FRONTEND_MOUNTED
    dist = (
        Path(settings.frontend_dist)
        if settings.frontend_dist
        else (Path(__file__).resolve().parents[2] / "frontend" / "dist")
    ).resolve()
    index = dist / "index.html"
    if not index.is_file():
        return

    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="spa-assets")
    FRONTEND_MOUNTED = True

    html = index.read_text(encoding="utf-8", errors="replace")
    for reference in re.findall(r'(?:src|href)="(/assets/[^"]+)"', html):
        if not (dist / reference.lstrip("/")).is_file():
            FRONTEND_MISSING_ASSETS.append(reference)

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        # This route is the last one registered, so it catches everything the
        # API did not claim. An unmatched /api path is a genuine 404 and must
        # not be answered with the HTML shell -- that turns a typo into a
        # confusing "unexpected token <" in the client.
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404, detail="not found")

        candidate = (dist / path).resolve()
        # Serve real files, but only ones inside dist: `path` is attacker-
        # controlled and may contain traversal segments.
        if path and candidate.is_file() and dist in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(index)


_mount_frontend()
