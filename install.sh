#!/bin/sh
# Homeline one-command setup, for macOS and Linux:
#
#   curl -fsSL https://raw.githubusercontent.com/ArunJoseph19/homeline/main/install.sh | sh
#
# Run it again at any time to update. It never asks for or stores a password.
# Optional settings: HOMELINE_FOLDER (your code folder), HOMELINE_MODE (auto or plan),
# HOMELINE_DIR (where to keep Homeline, default ~/homeline).
set -eu

REPO="${HOMELINE_REPO:-https://github.com/ArunJoseph19/homeline}"
DIR="${HOMELINE_DIR:-$HOME/homeline}"
CONFIG="${CLAUDE_BRIDGE_HOME:-$HOME/.claude-bridge}/config.json"
OS=$(uname -s)
export HOMELINE_INSTALLER=1

say() { printf '\n\033[1m%s\033[0m\n' "$1"; }
stop() { printf '\n\033[31m%s\033[0m\n' "$1" >&2; exit 1; }
# `curl | sh` feeds this script on stdin, so questions are read from the terminal.
ask() {
  if [ -r /dev/tty ] && { true </dev/tty; } 2>/dev/null; then
    printf '%s ' "$1" >/dev/tty
    read -r answer </dev/tty || answer=""
  else
    answer=""
  fi
  printf '%s' "$answer"
}

say "Homeline setup"
case "$OS" in Darwin|Linux) ;; *) stop "This works on macOS and Linux. On Windows, follow the steps in the README." ;; esac
command -v git >/dev/null 2>&1 || stop "Please install git first, then run this again."

# Tailscale gives this computer its public HTTPS address.
TS=""
[ -x /Applications/Tailscale.app/Contents/MacOS/Tailscale ] && TS=/Applications/Tailscale.app/Contents/MacOS/Tailscale
[ -z "$TS" ] && command -v tailscale >/dev/null 2>&1 && TS=$(command -v tailscale)
[ -n "$TS" ] || stop "Install Tailscale and sign in first: https://tailscale.com/download"
"$TS" status >/dev/null 2>&1 || stop "Tailscale isn't connected. Open it, sign in, and run this again."
echo "  Tailscale: ok"

# Claude Code does the work on this computer.
PATH="$PATH:$HOME/.local/bin:$HOME/.claude/local:/opt/homebrew/bin:/usr/local/bin"
command -v claude >/dev/null 2>&1 || stop "Install Claude Code first: https://code.claude.com/docs"
claude auth status >/dev/null 2>&1 || stop "Claude Code isn't signed in. Run: claude   then type /login, and run this again."
echo "  Claude Code: ok"

if ! command -v uv >/dev/null 2>&1; then
  echo "  Installing uv, which runs Homeline..."
  curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null
  PATH="$HOME/.local/bin:$PATH"
  command -v uv >/dev/null 2>&1 || stop "uv didn't install. See https://docs.astral.sh/uv/"
fi
echo "  uv: ok"

if [ -d "$DIR/.git" ]; then
  echo "  Updating Homeline in $DIR"
  git -C "$DIR" pull -q --ff-only || stop "Couldn't update $DIR. Check it for changes of your own."
else
  [ -e "$DIR" ] && stop "$DIR already exists and isn't Homeline. Set HOMELINE_DIR to another folder."
  echo "  Downloading Homeline to $DIR"
  git clone -q "$REPO" "$DIR"
fi
cd "$DIR"

if [ "$OS" = Linux ]; then
  # Lets Homeline open its address without sudo, and keep running after you log out.
  say "Linux needs two settings that require your password once (sudo):"
  echo "  - let you run Tailscale Funnel without sudo"
  echo "  - keep Homeline running after you log out"
  sudo "$TS" set --operator="$USER" || stop "Couldn't change the Tailscale setting."
  sudo loginctl enable-linger "$USER" 2>/dev/null || echo "  (Couldn't keep it running after log-out. It runs while you're logged in.)"
fi

if [ -f "$CONFIG" ]; then
  say "Homeline is already set up here, so this only updates it."
  uv run -q claude_bridge.py install
  uv run -q claude_bridge.py doctor || true
  echo
  echo "To connect another Claude account, run: uv run $DIR/claude_bridge.py pair"
  exit 0
fi

FOLDER="${HOMELINE_FOLDER:-}"
if [ -z "$FOLDER" ]; then
  for guess in "$HOME/Documents/GitHub" "$HOME/code" "$HOME/projects" "$HOME/src"; do
    [ -d "$guess" ] && { DEFAULT=$guess; break; }
  done
  DEFAULT="${DEFAULT:-$HOME}"
  say "Which folder holds your code? Claude Code works there, and files are shared there."
  FOLDER=$(ask "Folder [$DEFAULT]:")
  FOLDER="${FOLDER:-$DEFAULT}"
fi
case "$FOLDER" in "~"*) FOLDER="$HOME${FOLDER#\~}" ;; esac
[ -d "$FOLDER" ] || stop "No such folder: $FOLDER"

MODE="${HOMELINE_MODE:-}"
if [ -z "$MODE" ]; then
  say "Should Claude Code be allowed to change files and run commands for your chats?"
  echo "  Yes: it works on its own, with Claude Code's safety checks."
  echo "  No: it can only look and plan. You can change this later by running this again."
  case $(ask "Allow changes? [Y/n]:") in [Nn]*) MODE=plan ;; *) MODE=auto ;; esac
fi

say "Setting up..."
uv run -q claude_bridge.py setup --root "$FOLDER" --mode "$MODE" --port "${HOMELINE_PORT:-8787}" > setup.out \
  || { cat setup.out; rm -f setup.out; stop "Setup failed. See the message above."; }
rm -f setup.out
uv run -q claude_bridge.py install
uv run -q claude_bridge.py doctor || stop "Something isn't right. See the message above, or open an issue: $REPO/issues"

LINK=$(uv run -q claude_bridge.py link)
say "Done. Last step, in Claude:"
echo "  1. Open this link. It fills in the connector for you:"
echo
echo "     $LINK"
echo
echo "  2. Click Add, then Connect, then Approve."
echo "  3. In a chat, say: List my Claude Code sessions."
echo
echo "The Approve page is open for 15 minutes. After that, run: uv run $DIR/claude_bridge.py pair"
if [ -z "${HOMELINE_NO_BROWSER:-}" ]; then
  if [ "$OS" = Darwin ]; then open "$LINK" 2>/dev/null || true
  elif command -v xdg-open >/dev/null 2>&1 && [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then xdg-open "$LINK" >/dev/null 2>&1 || true
  fi
fi
