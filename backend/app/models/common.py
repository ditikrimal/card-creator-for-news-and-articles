"""Shared scalar types."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

#: ``#RGB``, ``#RRGGBB`` or ``#RRGGBBAA``.
HexColor = Annotated[str, Field(pattern=r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")]

Unit = Annotated[float, Field(ge=0.0, le=1.0)]
