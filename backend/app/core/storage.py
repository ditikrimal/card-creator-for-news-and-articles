"""A tiny JSON document store.

Deliberately boring: brand settings, the advertisement library and the asset
registry are small, low-write documents.  Keeping them as plain JSON files
means the app has no database dependency, while the ``JsonStore`` interface is
narrow enough that swapping in a real database later touches only this module.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any

from .paths import DATA_DIR


class JsonStore:
    """A single JSON document on disk, guarded by a process-wide lock."""

    def __init__(self, name: str, default: Any) -> None:
        self._path = DATA_DIR / f"{name}.json"
        self._default = default
        self._lock = threading.RLock()

    @property
    def path(self) -> Path:
        return self._path

    def read(self) -> Any:
        with self._lock:
            if not self._path.is_file():
                return json.loads(json.dumps(self._default))
            try:
                return json.loads(self._path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                # A corrupt document should not take the whole app down; fall
                # back to defaults and let the next write heal the file.
                return json.loads(json.dumps(self._default))

    def write(self, document: Any) -> Any:
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            # Write to a temp file in the same directory, then replace, so a
            # crash mid-write cannot truncate the existing document.
            fd, tmp_name = tempfile.mkstemp(dir=self._path.parent, suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    json.dump(document, handle, ensure_ascii=False, indent=2)
                os.replace(tmp_name, self._path)
            except BaseException:
                Path(tmp_name).unlink(missing_ok=True)
                raise
            return document

    def update(self, mutate) -> Any:
        """Read-modify-write under the lock.  ``mutate`` returns the new doc."""
        with self._lock:
            return self.write(mutate(self.read()))
