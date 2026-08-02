"""Loads template definitions from JSON.

Templates are data, not code: adding a layout means dropping a ``.json`` file
into ``app/templates/definitions/``.  In debug mode the files are re-read on
every request so a designer can iterate without restarting the server.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from ..config import settings
from ..core.paths import TEMPLATE_DEFS_DIR


@dataclass
class TemplateDefinition:
    id: str
    name: str
    description: str = ""
    tags: list[str] = field(default_factory=list)
    tokens: dict[str, str] = field(default_factory=dict)
    canvas: dict = field(default_factory=dict)
    font_roles: dict[str, str] = field(default_factory=dict)
    defaults: dict = field(default_factory=dict)
    root: dict = field(default_factory=dict)
    #: Sort order in the picker.
    order: int = 100

    @property
    def summary(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "tags": self.tags,
            "defaults": self.defaults,
            "accentHint": self.tokens.get("accent_hint", ""),
        }


class TemplateRegistry:
    def __init__(self, directory: Path = TEMPLATE_DEFS_DIR, watch: bool | None = None) -> None:
        self.directory = directory
        # Hot reload lets a designer iterate without restarting; in production
        # it would stat the directory on every request for nothing.
        self.watch = settings.debug if watch is None else watch
        self._cache: dict[str, TemplateDefinition] = {}
        self._signature: tuple | None = None
        self.reload()

    def _current_signature(self) -> tuple:
        return tuple(
            sorted((path.name, path.stat().st_mtime_ns) for path in self.directory.glob("*.json"))
        )

    def reload(self) -> None:
        definitions: dict[str, TemplateDefinition] = {}
        errors: list[str] = []
        for path in sorted(self.directory.glob("*.json")):
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as error:
                errors.append(f"{path.name}: {error}")
                continue
            template_id = raw.get("id") or path.stem
            definitions[template_id] = TemplateDefinition(
                id=template_id,
                name=raw.get("name", template_id),
                description=raw.get("description", ""),
                tags=raw.get("tags", []),
                tokens=raw.get("tokens", {}),
                canvas=raw.get("canvas", {}),
                font_roles=raw.get("fontRoles", raw.get("font_roles", {})),
                defaults=raw.get("defaults", {}),
                root=raw.get("root", {}),
                order=raw.get("order", 100),
            )
        if errors and not definitions:
            raise RuntimeError("no usable templates: " + "; ".join(errors))
        self._cache = definitions
        self._signature = self._current_signature()
        self.errors = errors

    def _refresh_if_stale(self) -> None:
        if not self.watch:
            return
        if self._current_signature() != self._signature:
            self.reload()

    def list(self) -> list[TemplateDefinition]:
        self._refresh_if_stale()
        return sorted(self._cache.values(), key=lambda t: (t.order, t.name))

    def get(self, template_id: str | None) -> TemplateDefinition:
        self._refresh_if_stale()
        if template_id and template_id in self._cache:
            return self._cache[template_id]
        templates = self.list()
        if not templates:
            raise RuntimeError("template registry is empty")
        return templates[0]

    def exists(self, template_id: str) -> bool:
        self._refresh_if_stale()
        return template_id in self._cache


_registry: TemplateRegistry | None = None


def get_template_registry() -> TemplateRegistry:
    global _registry
    if _registry is None:
        _registry = TemplateRegistry()
    return _registry
