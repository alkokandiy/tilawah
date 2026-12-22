#!/usr/bin/env bash
# Install Tilawah on Fedora/RHEL/CentOS.
#
# Usage:
#   bash scripts/setup-fedora.sh
set -euo pipefail

SRC="git+https://github.com/alkokandiy/tilawah.git"

# --- audio deps -------------------------------------------------------------
# mpv and the full ffmpeg are NOT in Fedora's own repositories: both live in
# RPM Fusion (ffmpeg because of patent-encumbered codecs, mpv because it links
# against it). `dnf install -y mpv ffmpeg` on a stock Fedora fails with "No
# match for argument". So: offer RPM Fusion, and degrade cleanly if the user
# does not want third-party repos.
FEDORA_VER="$(rpm -E %fedora 2>/dev/null || echo "")"

enable_rpmfusion() {
  [ -n "$FEDORA_VER" ] || return 1
  echo "enabling RPM Fusion (free + nonfree) - mpv and ffmpeg live there..."
  sudo dnf install -y \
    "https://mirrors.rpmfusion.org/free/fedora/rpmfusion-free-release-${FEDORA_VER}.noarch.rpm" \
    "https://mirrors.rpmfusion.org/nonfree/fedora/rpmfusion-nonfree-release-${FEDORA_VER}.noarch.rpm"
}

if ! rpm -q rpmfusion-free-release >/dev/null 2>&1; then
  enable_rpmfusion || echo "could not enable RPM Fusion - continuing without it" >&2
fi

echo "installing audio deps via dnf..."
if ! sudo dnf install -y mpv ffmpeg; then
  echo "mpv/ffmpeg unavailable - trying Fedora's own ffmpeg-free instead" >&2
  # ffmpeg-free ships ffplay, which Tilawah uses as its playback fallback, and
  # the loudness scan behind the pulse visualizer.
  sudo dnf install -y ffmpeg-free || \
    echo "no ffmpeg at all: playback will need mpv. Run 'tilawah doctor'." >&2
fi
sudo dnf install -y yt-dlp || \
  echo "yt-dlp unavailable from dnf - pipx will not install it either; the YouTube shelf stays empty until you add it." >&2

if ! command -v mpv >/dev/null 2>&1; then
  echo ""
  echo "NOTE: mpv is not installed. Tilawah still plays through ffplay, but"
  echo "      seeking restarts the track. For full transport control:"
  echo "        sudo dnf install mpv    # needs RPM Fusion enabled"
fi

# --- tilawah ----------------------------------------------------------------
# Fedora 39+ marks the system Python PEP 668 "externally managed": a plain
# `pip3 install --user` aborts with `error: externally-managed-environment`.
if ! command -v pipx >/dev/null 2>&1; then
  echo "installing pipx..."
  sudo dnf install -y pipx || true
fi

if command -v pipx >/dev/null 2>&1; then
  echo "installing tilawah via pipx..."
  pipx install --force "$SRC"
  pipx ensurepath >/dev/null 2>&1 || true
else
  echo "pipx unavailable - falling back to pip --break-system-packages" >&2
  pip3 install --user --break-system-packages "$SRC"
fi

echo ""
echo "done. type: tilawah"
echo "(new shell needed if 'tilawah' is not found yet - pipx just added ~/.local/bin to your PATH)"
