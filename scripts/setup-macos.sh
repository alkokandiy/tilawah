#!/usr/bin/env bash
# Install Tilawah on macOS via Homebrew + pipx.
# Pre-requisite: Homebrew (https://brew.sh).
#
# This is the FALLBACK path. The supported install is the tap:
#   brew install alkokandiy/tap/tilawah
# Use this script when you want Tilawah straight from git (unreleased main),
# or when the tap is unavailable.
#
# Usage:
#   bash scripts/setup-macos.sh
set -euo pipefail

SRC="git+https://github.com/alkokandiy/tilawah.git"

if ! command -v brew >/dev/null 2>&1; then
  echo "homebrew not found. install it first: https://brew.sh" >&2
  exit 1
fi

echo "installing audio deps via brew..."
brew install mpv yt-dlp ffmpeg

# Homebrew's Python is PEP 668 "externally managed" exactly like Arch's and
# Fedora's: `pip3 install --user` aborts with
# `error: externally-managed-environment`. (And even where it does not, a
# Homebrew-Python --user install lands in ~/Library/Python/3.x/bin, not in
# ~/.local/bin - which is why the old PATH hint here was wrong.) pipx is the
# supported path and manages the PATH itself.
if ! command -v pipx >/dev/null 2>&1; then
  echo "installing pipx..."
  brew install pipx
fi

echo "installing tilawah via pipx..."
pipx install --force "$SRC"
# Homebrew's pipx puts entry points in ~/.local/bin; ensurepath adds that to
# the shell profile if it is not already there, and is a no-op when it is.
pipx ensurepath >/dev/null 2>&1 || true

echo ""
echo "done. type: tilawah"
echo "(if 'tilawah' is not found, open a new terminal - pipx just updated your shell profile)"
