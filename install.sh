#!/usr/bin/env bash
# One-line non-root installer for LLM Pulse (Web + TUI monitor for Linux)
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/leter/llm-pulse/main/install.sh | bash
#   curl -fsSL https://raw.githubusercontent.com/leter/llm-pulse/main/install.sh | bash -s -- --uninstall
set -euo pipefail

REPO_URL="${LLM_PULSE_REPO:-https://github.com/leter/llm-pulse.git}"
VENV_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/llm-pulse-venv"
BIN_DIR="${XDG_BIN_HOME:-$HOME/.local/bin}"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
UNIT_FILE="$UNIT_DIR/llm-pulse.service"

if [[ "${1:-}" == "--uninstall" ]]; then
  echo "Uninstalling llm-pulse..."
  if command -v systemctl >/dev/null 2>&1; then
    systemctl --user disable --now llm-pulse.service 2>/dev/null || true
  fi
  rm -f "$UNIT_FILE" "$BIN_DIR/llm-pulse" "$BIN_DIR/llm-pulse-tui"
  rm -rf "$VENV_DIR"
  if command -v systemctl >/dev/null 2>&1; then
    systemctl --user daemon-reload 2>/dev/null || true
  fi
  echo "Done. llm-pulse has been removed."
  exit 0
fi

command -v python3 >/dev/null 2>&1 || { echo "Error: python3 (>=3.10) is required." >&2; exit 1; }

echo "Creating isolated venv at $VENV_DIR ..."
python3 -m venv "$VENV_DIR"
"$VENV_DIR/bin/pip" install --quiet --upgrade pip

if [[ -f "./pyproject.toml" && -d "./src/llm_pulse" ]]; then
  echo "Installing llm-pulse from local checkout..."
  "$VENV_DIR/bin/pip" install --quiet .
else
  echo "Installing llm-pulse from $REPO_URL ..."
  "$VENV_DIR/bin/pip" install --quiet "git+$REPO_URL"
fi

mkdir -p "$BIN_DIR"
ln -sf "$VENV_DIR/bin/llm-pulse" "$BIN_DIR/llm-pulse"
ln -sf "$VENV_DIR/bin/llm-pulse-tui" "$BIN_DIR/llm-pulse-tui"

if command -v systemctl >/dev/null 2>&1 && systemctl --user status >/dev/null 2>&1; then
  mkdir -p "$UNIT_DIR"
  cat > "$UNIT_FILE" <<EOF
[Unit]
Description=LLM Pulse Minimalist Real-Time Monitor
After=network-online.target
StartLimitIntervalSec=60
StartLimitBurst=5

[Service]
Type=simple
Environment=LLM_PULSE_BIND=127.0.0.1
Environment=LLM_PULSE_PORT=3001
Environment=LLM_PULSE_ALLOWED_CIDRS=127.0.0.0/8,::1/128
ExecStart=$VENV_DIR/bin/llm-pulse serve
Restart=on-failure
RestartSec=3
NoNewPrivileges=yes
PrivateTmp=yes
UMask=0077
MemoryMax=128M
TasksMax=32
LimitNOFILE=256

[Install]
WantedBy=default.target
EOF
  systemctl --user daemon-reload
  systemctl --user enable --now llm-pulse.service
  echo ""
  echo "Installed and started systemd user service: llm-pulse.service"
  echo "  Web UI:   http://127.0.0.1:3001/"
  echo "  Terminal: llm-pulse tui"
else
  echo ""
  echo "Installed to $BIN_DIR/llm-pulse"
  echo "  Run web server: llm-pulse serve"
  echo "  Run terminal:   llm-pulse tui"
fi
