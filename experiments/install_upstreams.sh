#!/usr/bin/env bash
# Install upstream packages and check out author code, never patch upstream.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEST="$(realpath -m "${1:-$ROOT/.upstream-env}")"
PYTHON="${PYTHON:-python3}"
mkdir -p "$DEST"
"$PYTHON" -m venv "$DEST/venv"
P="$DEST/venv/bin/python"
"$P" -m pip install \
  pandas==2.3.3 lxml tabulate jinja2 numpy openpyxl \
  table2rules==0.6.4 ltem-core==0.1.1 langchain-community==0.4.2 \
  beautifulsoup4 fastapi tiktoken
checkout() {
  local repo="$1" rev="$2" path="$3"
  if [[ ! -e "$path" ]]; then
    git clone --no-checkout "$repo" "$path"
    git -C "$path" checkout --detach "$rev"
  fi
  [[ "$(git -C "$path" rev-parse HEAD)" == "$rev" ]]
  [[ -z "$(git -C "$path" status --porcelain --untracked-files=no)" ]]
}
checkout https://github.com/microsoft/TableProvider.git \
  8cf2329208b8299875944ce2934ec69dd85a668a "$DEST/TableProvider"
# Official HtmlRAG package has large model dependencies; isolate it.
if [[ "${INSTALL_HTMLRAG:-0}" == "1" ]]; then
  checkout https://github.com/plageon/HtmlRAG.git \
    93de4a63e1a82d7d6dabf27b0ec23ecd596f3c27 "$DEST/HtmlRAG"
  "$PYTHON" -m venv "$DEST/htmlrag-venv"
  H="$DEST/htmlrag-venv/bin/python"
  "$H" -m pip install "$DEST/HtmlRAG/toolkit"
  "$H" -m pip freeze --all > "$DEST/htmlrag-requirements.lock"
fi
"$P" -m pip freeze --all > "$DEST/requirements.lock"
echo "TABLEPROVIDER_ROOT=$DEST/TableProvider"
echo "PYTHON=$P"
if [[ "${INSTALL_HTMLRAG:-0}" == "1" ]]; then
  echo "HTMLRAG_PYTHON=$DEST/htmlrag-venv/bin/python"
  echo "HTMLRAG_ROOT=$DEST/HtmlRAG"
fi
