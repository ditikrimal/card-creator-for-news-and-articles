#!/usr/bin/env bash
#
# Build step for Render's native Python runtime.
#
# Deliberately does no Node work: Render's runtimes are isolated per language,
# so `npm` is not available here. The studio is built locally and committed, and
# this script checks that it actually arrived rather than letting the service
# start with no interface.

set -euo pipefail

echo "==> Python $(python --version 2>&1)"

echo "==> Installing dependencies"
python -m pip install --upgrade pip --quiet
python -m pip install -r backend/requirements.txt --quiet

echo "==> Checking the built studio"
if [ ! -f frontend/dist/index.html ]; then
  echo "ERROR: frontend/dist/index.html is missing."
  echo "       Render cannot build it -- there is no Node in the Python runtime."
  echo "       Run 'npm run build' in frontend/ and commit frontend/dist."
  exit 1
fi
echo "    ok  frontend/dist present"

# A build committed from older sources deploys the previous interface with no
# error anywhere, which is a miserable thing to debug.
python backend/scripts/check_frontend_stamp.py

# Static instances are generated from the committed variable fonts: a third of
# the size in the repository, and the two can never fall out of sync.
echo "==> Building font weights"
python backend/scripts/build_fonts.py

# The failure this guards against is specific: everything imports, the server
# starts, the health check passes -- and every thumbnail ships with Devanagari
# rendered as tofu boxes, or with no masthead. Fail the build instead.
echo "==> Verifying the rendering stack"
python backend/scripts/verify_runtime.py

echo "==> Build complete"
