#!/usr/bin/env bash
# Install Tilawah on Arch/Manjaro.
#
# Usage:
#   bash scripts/setup-arch.sh
set -euo pipefail

SRC="git+https://github.com/alkokandiy/tilawah.git"

echo "installing audio deps via pacman..."
sudo pacman -S --needed --noconfirm mpv yt-dlp ffmpeg

# Arch's system Python is PEP 668 "externally managed": `pip install --user`
# exits with `error: externally-managed-environment` and installs nothing.
# pipx is the supported path — it puts Tilawah in its own venv and links the
# `tilawah` entry point into ~/.local/bin.
if ! command -v pipx >/dev/null 2>&1; then
  echo "installing pipx..."
  sudo pacman -S --needed --noconfirm python-pipx
fi

if command -v pipx >/dev/null 2>&1; then
  echo "installing tilawah via pipx..."
  pipx install --force "$SRC"
  # pipx ensurepath appends ~/.local/bin to the shell profile if it is missing,
  # and is a no-op when it is already there.
  pipx ensurepath >/dev/null 2>&1 || true
else
  # Only reached if python-pipx is genuinely unavailable. --break-system-packages
  # overrides PEP 668 and writes into the distro's Python; it is the fallback,
  # not the recommendation.
  echo "pipx unavailable — falling back to pip --break-system-packages" >&2
  pip install --user --break-system-packages "$SRC"
fi

echo ""
echo "done. type: tilawah"
echo "(new shell needed if 'tilawah' is not found yet - pipx just added ~/.local/bin to your PATH)"
