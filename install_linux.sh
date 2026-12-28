#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
VENV="$ROOT/.venv"
BACKEND="CPU"
CUDA_VERSION="cu121"

usage() {
  echo "Usage: ./install_linux.sh [--backend cpu|vulkan|cuda] [--cuda-version cu121]"
}
while (($#)); do
  case "$1" in
    --backend) (($# >= 2)) || { usage >&2; exit 2; }; BACKEND="${2^^}"; shift 2 ;;
    --cuda-version) (($# >= 2)) || { usage >&2; exit 2; }; CUDA_VERSION="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done
[[ "$BACKEND" =~ ^(CPU|VULKAN|CUDA)$ ]] || { echo "Invalid backend: choose CPU, Vulkan, or CUDA." >&2; exit 2; }
[[ "$CUDA_VERSION" =~ ^(cu118|cu121|cu122|cu123|cu124|cu125|cu130|cu132)$ ]] || { echo "Invalid CUDA version: $CUDA_VERSION" >&2; exit 2; }

# Prefer the supported interpreters, not the system's potentially newer python3.
if [[ -z "${PYTHON:-}" ]]; then
  for candidate in python3.13 python3.12 python3; do
    if command -v "$candidate" >/dev/null 2>&1 &&
       "$candidate" -c 'import sys; sys.exit(0 if sys.version_info[:2] in ((3,12), (3,13)) else 1)' >/dev/null 2>&1; then
      PYTHON="$candidate"
      break
    fi
  done
fi
if [[ -z "${PYTHON:-}" ]] || ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "Compatible Python not found. Install Python 3.12 or 3.13, or set PYTHON to its path." >&2
  exit 1
fi
"$PYTHON" -c 'import sys; print("Python", sys.version.split()[0]); sys.exit(0 if sys.version_info[:2] in ((3,12), (3,13)) else 1)' || {
  echo "Incompatible Python version. This Beta supports Python 3.12 and 3.13." >&2; exit 1;
}
if ! command -v cc >/dev/null 2>&1 && ! command -v gcc >/dev/null 2>&1; then
  echo "Warning: C compiler not found. The selected backend requires a compatible binary wheel." >&2
fi

if [[ ! -x "$VENV/bin/python" ]]; then
  echo "Creating virtual environment in $VENV ..."
  "$PYTHON" -m venv "$VENV" || { echo "Failed to create virtual environment; check the python3-venv package." >&2; exit 1; }
fi
VPY="$VENV/bin/python"
"$VPY" -c 'import sys; sys.exit(0 if sys.version_info[:2] in ((3,12), (3,13)) else 1)' || {
  echo "The .venv environment uses an incompatible Python version. Remove only .venv and run again." >&2; exit 1;
}

case "$BACKEND" in
  CPU) INDEX="https://abetlen.github.io/llama-cpp-python/whl/cpu" ;;
  VULKAN) INDEX="https://abetlen.github.io/llama-cpp-python/whl/vulkan" ;;
  CUDA)
    [[ "$("$VPY" -c 'import sys; print(sys.version_info.minor)')" -le 12 ]] || {
      echo "For CUDA with current dependencies, use Python 3.12." >&2; exit 1;
    }
    INDEX="https://abetlen.github.io/llama-cpp-python/whl/$CUDA_VERSION" ;;
esac

echo "Updating pip ..."
"$VPY" -m pip install --upgrade pip || { echo "Could not update pip; check the network." >&2; exit 1; }
echo "Installing dependencies with the $BACKEND backend (no local compilation) ..."
"$VPY" -m pip install --only-binary=:all: --force-reinstall --extra-index-url "$INDEX" -r "$ROOT/requirements.txt" || {
  echo "Failed to obtain compatible wheels. Check the network, Python version/architecture, and backend dependencies." >&2; exit 1;
}
"$VPY" -m pip check || { echo "The environment contains inconsistent dependencies." >&2; exit 1; }
"$VPY" -c 'import sys; from llama_cpp import Llama, llama_backend_init, llama_backend_free, llama_supports_gpu_offload; import colorama, prompt_toolkit; llama_backend_init(); gpu = llama_supports_gpu_offload(); llama_backend_free(); print("llama-cpp-python backend initialized; GPU offload:", gpu); sys.exit(0 if sys.argv[1] == "CPU" or gpu else 1)' "$BACKEND" || {
  echo "Could not load the native backend. Check system libraries and GPU drivers." >&2; exit 1;
}
printf 'Installation complete. Start with: bash %q\n' "$ROOT/run_linux"
