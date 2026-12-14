#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
VENV="$ROOT/.venv"
BACKEND="CPU"
CUDA_VERSION="cu121"

usage() {
  echo "Uso: ./install_linux.sh [--backend cpu|vulkan|cuda] [--cuda-version cu121]"
}
while (($#)); do
  case "$1" in
    --backend) (($# >= 2)) || { usage >&2; exit 2; }; BACKEND="${2^^}"; shift 2 ;;
    --cuda-version) (($# >= 2)) || { usage >&2; exit 2; }; CUDA_VERSION="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Opção desconhecida: $1" >&2; usage >&2; exit 2 ;;
  esac
done
[[ "$BACKEND" =~ ^(CPU|VULKAN|CUDA)$ ]] || { echo "Backend inválido: escolha CPU, Vulkan ou CUDA." >&2; exit 2; }
[[ "$CUDA_VERSION" =~ ^(cu118|cu121|cu122|cu123|cu124|cu125|cu130|cu132)$ ]] || { echo "Versão CUDA inválida: $CUDA_VERSION" >&2; exit 2; }

PYTHON="${PYTHON:-python3}"
command -v "$PYTHON" >/dev/null 2>&1 || { echo "Python 3 não encontrado. Instale Python 3.12 ou mais recente e tente novamente." >&2; exit 1; }
"$PYTHON" -c 'import sys; print("Python", sys.version.split()[0]); sys.exit(0 if (3,12) <= sys.version_info[:2] <= (3,15) else 1)' || {
  echo "Versão Python incompatível. Este instalador aceita Python 3.12 a 3.15." >&2; exit 1;
}
if ! command -v cc >/dev/null 2>&1 && ! command -v gcc >/dev/null 2>&1; then
  echo "Aviso: compilador C não encontrado. O backend escolhido precisa de wheel binário compatível." >&2
fi

if [[ ! -x "$VENV/bin/python" ]]; then
  echo "Criando ambiente virtual em $VENV ..."
  "$PYTHON" -m venv "$VENV" || { echo "Falha ao criar ambiente virtual; confira o pacote python3-venv." >&2; exit 1; }
fi
VPY="$VENV/bin/python"
"$VPY" -c 'import sys; sys.exit(0 if (3,12) <= sys.version_info[:2] <= (3,15) else 1)' || {
  echo "O ambiente .venv usa uma versão Python incompatível. Remova apenas .venv e execute novamente." >&2; exit 1;
}

case "$BACKEND" in
  CPU) INDEX="https://abetlen.github.io/llama-cpp-python/whl/cpu" ;;
  VULKAN) INDEX="https://abetlen.github.io/llama-cpp-python/whl/vulkan" ;;
  CUDA)
    [[ "$("$VPY" -c 'import sys; print(sys.version_info.minor)')" -le 12 ]] || {
      echo "Para CUDA com as dependências atuais, use Python 3.12; CPU aceita Python 3.15." >&2; exit 1;
    }
    INDEX="https://abetlen.github.io/llama-cpp-python/whl/$CUDA_VERSION" ;;
esac

echo "Atualizando pip ..."
"$VPY" -m pip install --upgrade pip || { echo "Não foi possível atualizar pip; verifique a rede." >&2; exit 1; }
echo "Instalando dependências com backend $BACKEND (sem compilação local) ..."
"$VPY" -m pip install --only-binary=:all: --force-reinstall --extra-index-url "$INDEX" -r "$ROOT/requirements.txt" || {
  echo "Falha ao obter wheels compatíveis. Confira rede, versão/arquitetura do Python e dependências do backend." >&2; exit 1;
}
"$VPY" -m pip check || { echo "O ambiente contém dependências inconsistentes." >&2; exit 1; }
"$VPY" -c 'import sys; from llama_cpp import Llama, llama_supports_gpu_offload; import colorama; gpu = llama_supports_gpu_offload(); print("llama-cpp-python importado; offload GPU:", gpu); sys.exit(0 if sys.argv[1] == "CPU" or gpu else 1)' "$BACKEND" || {
  echo "Não foi possível carregar o backend nativo. Confira bibliotecas do sistema e driver de GPU." >&2; exit 1;
}
echo "Instalação concluída. Inicie com: $VPY $ROOT/Main.py"
