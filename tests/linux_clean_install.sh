#!/usr/bin/env bash
# Reproduce a CPU-only Beta installation from a clean distribution ZIP.
set -Eeuo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ -z "${PYTHON:-}" ]]; then
  for candidate in python3.13 python3.12; do
    if command -v "$candidate" >/dev/null 2>&1; then PYTHON="$candidate"; break; fi
  done
fi
[[ -n "${PYTHON:-}" ]] || { echo "Set PYTHON to a Python 3.12 or 3.13 interpreter." >&2; exit 1; }
PYTHON="$(command -v "$PYTHON")"
"$PYTHON" -c 'import sys; assert sys.version_info[:2] in ((3,12),(3,13)), "Python 3.12 or 3.13 required"'
WORK="$(mktemp -d)"
trap 'rm -rf -- "$WORK"' EXIT
"$PYTHON" "$ROOT/package_project.py" --output "$WORK/dragonic.zip"
"$PYTHON" -m zipfile -e "$WORK/dragonic.zip" "$WORK/extracted"
cd "$WORK/extracted/Dragonic-4456-CLI"
[[ ! -e .venv ]] || { echo "Distribution included an unexpected virtual environment" >&2; exit 1; }
PYTHON="$PYTHON" bash install_linux.sh --backend cpu
VPY="$PWD/.venv/bin/python"
"$VPY" -m pip check
"$VPY" -m compileall -q . -x '/\.venv/'
"$VPY" -m unittest discover -s tests -v
"$VPY" Diagnostics.py --output "$WORK/diagnostics.json"
# Start the real CLI, navigate its English menu and exit. No GGUF is required.
printf '\n5\n' | TERM=dumb "$VPY" Main.py > "$WORK/menu.txt"
grep -F 'Dragonic shut down.' "$WORK/menu.txt"
echo "Clean Linux CPU installation, tests, diagnostics and menu smoke test passed."
