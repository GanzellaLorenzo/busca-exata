#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Check and (with consent) install the external dependencies of busca-exata.
set -u
set -o pipefail

ANYFETCH_MIN="0.8"
LIGHTPANDA_MIN="1.0"
INSTALL_URL="https://aliasmode.github.io/anyfetch/install.sh"
PYTHON_MIN="3.8"
MODE="check"
ASSUME_YES="no"

usage() {
  cat <<'EOF'
Uso: scripts/setup-deps.sh [--check|--install] [--yes]

  --check    Verifica Python 3.8+, anyfetch >= 0.8 e Lightpanda >= 1.0 (padrão).
  --install  Mostra o que será feito, pede confirmação e instala o anyfetch
             pelo instalador oficial. Requer --yes para rodar sem TTY.
  --yes      Não pergunta (use só depois de o usuário autorizar).
  -h, --help Mostra esta ajuda.
EOF
}

for arg in "$@"; do
  case "$arg" in
    --check) MODE="check" ;;
    --install) MODE="install" ;;
    --yes) ASSUME_YES="yes" ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Argumento desconhecido: $arg" >&2; usage >&2; exit 64 ;;
  esac
done

find_anyfetch() {
  if command -v anyfetch >/dev/null 2>&1; then
    command -v anyfetch
  elif [ -x "$HOME/.local/bin/anyfetch" ]; then
    echo "$HOME/.local/bin/anyfetch"
  else
    return 1
  fi
}

anyfetch_version() {
  "$1" --version 2>/dev/null | head -n 1 | awk '{print $2}'
}

version_ge() {
  awk -v a="$1" -v b="$2" 'BEGIN {
    split(a, x, "."); split(b, y, ".");
    for (i = 1; i <= 3; i++) {
      if ((x[i] + 0) > (y[i] + 0)) exit 0;
      if ((x[i] + 0) < (y[i] + 0)) exit 1;
    }
    exit 0;
  }'
}

check_python() {
  if ! command -v python3 >/dev/null 2>&1; then
    echo "ERRO: python3 não encontrado. Instale Python $PYTHON_MIN+." >&2
    return 1
  fi
  if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)'; then
    echo "ERRO: Python $(python3 -c 'import platform; print(platform.python_version())') encontrado; é preciso 3.8+." >&2
    return 1
  fi
  echo "OK: python3 $(python3 -c 'import platform; print(platform.python_version())')"
}

check_anyfetch() {
  BIN="$(find_anyfetch)" || {
    echo "FALTA: anyfetch não está no PATH nem em ~/.local/bin."
    return 1
  }
  VERSION="$(anyfetch_version "$BIN")"
  if [ -z "$VERSION" ]; then
    echo "ERRO: não consegui ler a versão de $BIN." >&2
    return 1
  fi
  if ! version_ge "$VERSION" "$ANYFETCH_MIN"; then
    echo "ERRO: anyfetch $VERSION encontrado; é preciso >= $ANYFETCH_MIN." >&2
    return 1
  fi
  echo "OK: anyfetch $VERSION ($BIN)"
}

install_anyfetch() {
  echo "Anyfetch é uma dependência externa (Apache-2.0), de github.com/aliasmode/anyfetch."
  echo "Ela não faz parte deste repositório. O instalador oficial vai baixar o binário"
  echo "e colocá-lo em ~/.local/bin. Ele também conecta o anyfetch aos harnesses"
  echo "detectados (anyfetch setup)."
  echo
  echo "Comando que será executado:"
  echo "  curl -fsSL $INSTALL_URL | sh"
  echo
  if [ "$ASSUME_YES" != "yes" ]; then
    if [ ! -t 0 ]; then
      echo "ERRO: sem TTY para confirmar. Rode você mesmo o comando acima ou use --yes após autorizar." >&2
      return 2
    fi
    printf "Continuar? [y/N] "
    read -r answer
    case "$answer" in
      y|Y|yes|YES) ;;
      *) echo "Instalação cancelada."; return 2 ;;
    esac
  fi
  if ! command -v curl >/dev/null 2>&1; then
    echo "ERRO: curl não encontrado. Instale o anyfetch manualmente: https://github.com/aliasmode/anyfetch/releases" >&2
    return 1
  fi
  if ! curl -fsSL "$INSTALL_URL" | sh; then
    echo "ERRO: o instalador falhou. Baixe manualmente em https://github.com/aliasmode/anyfetch/releases" >&2
    return 1
  fi
  hash -r 2>/dev/null || true
  check_anyfetch
}

check_lightpanda() {
  if command -v lightpanda >/dev/null 2>&1; then
    BIN="$(command -v lightpanda)"
  elif [ -x "$HOME/.local/bin/lightpanda" ]; then
    BIN="$HOME/.local/bin/lightpanda"
  else
    echo "AVISO: Lightpanda ausente; a cobertura completa depende dele (ou de um navegador com DOM)."
    echo "  macOS: brew install lightpanda-io/browser/lightpanda"
    echo "  Linux: https://github.com/lightpanda-io/browser/releases"
    echo "  Windows: use WSL ou um navegador com DevTools."
    return 1
  fi
  VERSION="$("$BIN" version 2>/dev/null | head -n 1 | awk '{print $1}')"
  if [ -z "$VERSION" ] || ! version_ge "$VERSION" "$LIGHTPANDA_MIN"; then
    echo "AVISO: Lightpanda ${VERSION:-desconhecido} encontrado; é preciso >= $LIGHTPANDA_MIN."
    return 1
  fi
  echo "OK: Lightpanda $VERSION ($BIN)"
}

echo "== busca-exata: dependências =="
python_ok=0
anyfetch_ok=0
lightpanda_ok=0
check_python || python_ok=1
check_anyfetch || anyfetch_ok=1
check_lightpanda || lightpanda_ok=1

if [ "$python_ok" -ne 0 ]; then
  exit 1
fi

if [ "$anyfetch_ok" -eq 0 ]; then
  if [ "$lightpanda_ok" -ne 0 ]; then
    echo "AVISO: sem Lightpanda, a skill roda em cobertura parcial."
  fi
  exit 0
fi

if [ "$MODE" = "install" ]; then
  install_anyfetch || exit $?
  if [ "$lightpanda_ok" -ne 0 ]; then
    echo "AVISO: Lightpanda ainda falta; a cobertura completa depende dele (ou de um navegador com DOM)."
    exit 0
  fi
  echo "Dependências prontas."
  exit 0
fi

echo
echo "Instale as dependências com:"
echo "  scripts/setup-deps.sh --install"
echo "ou manualmente:"
echo "  curl -fsSL $INSTALL_URL | sh"
echo "  macOS: brew install lightpanda-io/browser/lightpanda"
echo "  Linux: https://github.com/lightpanda-io/browser/releases"
exit 1
