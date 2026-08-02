"""Fail the build if the committed studio does not match the committed sources.

The interface is built locally and committed, because Render's Python runtime
has no Node. That makes one mistake easy and very confusing: change a
component, commit, deploy, and watch production serve the previous interface
with no error in any log.

``npm run build`` writes ``frontend/dist/.buildstamp`` -- a fingerprint of the
sources that produced the build. This recomputes that fingerprint from the
sources actually in the repository and compares. The two implementations must
agree exactly; see ``frontend/scripts/stamp-build.mjs``.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"

#: Everything that can change what `vite build` emits. Mirrors ROOTS in
#: stamp-build.mjs.
ROOTS = ["src", "index.html", "vite.config.ts", "package.json", "tsconfig.app.json"]


def _collect(target: str) -> list[str]:
    absolute = FRONTEND / target
    if absolute.is_dir():
        found: list[str] = []
        for entry in sorted(p.name for p in absolute.iterdir()):
            found.extend(_collect(f"{target}/{entry}"))
        return found
    return [target] if absolute.is_file() else []


def fingerprint() -> tuple[str, int]:
    files = sorted(name for root in ROOTS for name in _collect(root))
    digest = hashlib.sha256()
    for name in files:
        # Hash bytes, not decoded text: ``src/`` holds image assets, which Node
        # would decode lossily and Python refuses to decode at all -- the two
        # sides would disagree. CRLF is normalised because the repository stores
        # LF while a Windows working tree has CRLF.
        data = (FRONTEND / name).read_bytes().replace(b"\r\n", b"\n")
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(data)
        digest.update(b"\0")
    return digest.hexdigest(), len(files)


def main() -> int:
    stamp_file = FRONTEND / "dist" / ".buildstamp"
    if not stamp_file.is_file():
        print("ERROR: frontend/dist/.buildstamp is missing.")
        print("       Run 'npm run build' in frontend/ and commit frontend/dist.")
        return 1

    recorded = stamp_file.read_text(encoding="utf-8").splitlines()[0].strip()
    actual, count = fingerprint()

    if recorded != actual:
        print("ERROR: the committed studio was built from different sources.")
        print(f"       dist/.buildstamp : {recorded[:16]}…")
        print(f"       sources now      : {actual[:16]}…  ({count} files)")
        print()
        print("       The interface changed but was not rebuilt, so this deploy")
        print("       would serve the previous version with no error anywhere.")
        print("       Run 'npm run build' in frontend/ and commit frontend/dist.")
        return 1

    print(f"    ok  studio matches its sources ({count} files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
