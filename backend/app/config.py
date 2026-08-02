"""Application settings, read from the environment with sane local defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _split(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


@dataclass
class Settings:
    app_name: str = "News Thumbnail Studio"
    version: str = "0.3.0"
    debug: bool = field(default_factory=lambda: os.getenv("NTS_DEBUG", "1") == "1")

    #: Vite dev server origins allowed to call the API during development.
    cors_origins: list[str] = field(
        default_factory=lambda: _split(
            os.getenv(
                "NTS_CORS_ORIGINS",
                "http://localhost:5173,http://127.0.0.1:5173",
            )
        )
    )

    #: Hard cap on upload size, enforced before the bytes reach Pillow.
    max_upload_bytes: int = field(
        default_factory=lambda: int(os.getenv("NTS_MAX_UPLOAD_BYTES", 12 * 1024 * 1024))
    )

    #: Where the built frontend lives, if it has been built.
    frontend_dist: str = field(default_factory=lambda: os.getenv("NTS_FRONTEND_DIST", ""))


settings = Settings()
