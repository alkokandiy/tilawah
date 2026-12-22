#!/usr/bin/env bash
# Download the latest Tilawah .deb.
#
# The package is Architecture: all (pure Python, no compiled extensions), so
# the same file installs on amd64, arm64, armhf, i386, riscv64 - anywhere
# python3 >= 3.10 and dpkg exist. There is deliberately no architecture check.
#
# Usage:
#   bash scripts/download.sh            # downloads into the current directory
#   bash scripts/download.sh ~/Desktop  # downloads into ~/Desktop
set -euo pipefail

REPO="alkokandiy/tilawah"
# Default to the current directory, not /tmp: the printed install command then
# matches what the README tells people to run, and the file does not vanish on
# the next reboot.
OUTDIR="${1:-$PWD}"

die() { echo "tilawah: $*" >&2; exit 1; }

for tool in python3 curl; do
  command -v "$tool" >/dev/null 2>&1 || die "need '$tool' on PATH"
done

[ -d "$OUTDIR" ] || die "not a directory: $OUTDIR"
[ -w "$OUTDIR" ] || die "not writable: $OUTDIR"
# Absolute, so the printed `sudo apt install ...` line works pasted into any
# shell, from any working directory.
OUTDIR="$(cd "$OUTDIR" && pwd)"

# --- find the latest .deb on GitHub Releases --------------------------------
API="https://api.github.com/repos/$REPO/releases/latest"
RESP="$(curl -sSL -w '\n%{http_code}' "$API" 2>/dev/null || true)"
CODE="$(printf '%s' "$RESP" | tail -n 1)"
BODY="$(printf '%s' "$RESP" | sed '$d')"

case "$CODE" in
  200) ;;
  403|429)
    die "GitHub rate-limited this machine (HTTP $CODE). Wait an hour, or grab
     the .deb straight from https://github.com/$REPO/releases/latest" ;;
  404) die "no releases found at https://github.com/$REPO/releases" ;;
  "")  die "could not reach api.github.com - check network/DNS" ;;
  *)   die "GitHub returned HTTP $CODE for $API" ;;
esac

DEB_URL="$(printf '%s' "$BODY" | python3 -c '
import json, re, sys
try:
    rel = json.load(sys.stdin)
except ValueError:
    sys.exit("tilawah: GitHub returned something that is not JSON")
pat = re.compile(r"^tilawah_.*_all\.deb$")
hits = [a["browser_download_url"] for a in rel.get("assets", [])
        if pat.match(a.get("name", ""))]
if not hits:
    names = ", ".join(a.get("name", "?") for a in rel.get("assets", [])) or "(none)"
    sys.exit("tilawah: release %s has no tilawah_*_all.deb asset. Assets: %s"
             % (rel.get("tag_name", "?"), names))
print(hits[0])
')"

DEB_NAME="${DEB_URL##*/}"
DEST="$OUTDIR/$DEB_NAME"

echo "downloading $DEB_NAME"
curl -#fSL -o "$DEST" "$DEB_URL" || die "download failed: $DEB_URL"
[ -s "$DEST" ] || die "downloaded package is empty: $DEST"

echo "saved: $DEST"
echo ""
# apt needs a path with a slash in it to treat the argument as a file rather
# than a package name, so print the absolute path and let it be pasted as-is
# from any working directory.
echo "install it with:"
echo "  sudo apt install '$DEST'"
echo "  sudo apt install mpv yt-dlp ffmpeg   # playback + YouTube shelf"
