#!/bin/sh
# One-line Tilawah install (Debian/Ubuntu/Kali/Mint/...):
#   curl -sSL https://alkokandiy.github.io/tilawah/install.sh | sh
#
# This script is run through a pipe, so its stdin is the pipe at EOF: every
# command it calls must be non-interactive. `apt install` without -y reads EOF
# at its confirmation prompt and aborts, which is why -y and
# DEBIAN_FRONTEND=noninteractive below are load-bearing, not cosmetic.
set -eu

die() { echo "tilawah: $*" >&2; exit 1; }

for tool in python3 curl sudo; do
  command -v "$tool" >/dev/null 2>&1 \
    || die "need '$tool' on PATH. Install it, then re-run this script."
done

REPO="alkokandiy/tilawah"
API="https://api.github.com/repos/$REPO/releases/latest"

# Fetch the release JSON with curl (not urllib) so an HTTP error is a readable
# message rather than a Python traceback. -f makes curl fail on 4xx/5xx, and
# -w captures the status for the rate-limit case GitHub returns unauthenticated
# callers after ~60 requests/hour from one IP.
RESP="$(curl -sSL -w '\n%{http_code}' "$API" 2>/dev/null || true)"
CODE="$(printf '%s' "$RESP" | tail -n 1)"
BODY="$(printf '%s' "$RESP" | sed '$d')"

case "$CODE" in
  200) ;;
  403|429)
    die "GitHub rate-limited this machine (HTTP $CODE). Either wait an hour, or
     install from the APT repository instead, which has no rate limit:
       echo 'deb [trusted=yes] https://alkokandiy.github.io/tilawah/ ./' \\
         | sudo tee /etc/apt/sources.list.d/tilawah.list
       sudo apt update && sudo apt install tilawah" ;;
  404) die "no releases found at https://github.com/$REPO/releases" ;;
  "")  die "could not reach api.github.com. Check network/DNS and retry." ;;
  *)   die "GitHub returned HTTP $CODE for $API" ;;
esac

# Pick the asset by NAME, not by position: the release also carries an sdist,
# a wheel and Packages.gz, and their order in the assets array is not stable.
URL="$(printf '%s' "$BODY" | python3 -c '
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

# mktemp -d, not a fixed /tmp name: a fixed world-writable path can be
# pre-created as a symlink by another user and followed on write.
WORKDIR="$(mktemp -d "${TMPDIR:-/tmp}/tilawah-install.XXXXXXXX")" \
  || die "could not create a temporary directory"
trap 'rm -rf "$WORKDIR"' EXIT HUP INT TERM

DEB="$WORKDIR/${URL##*/}"
echo "fetching $URL"
curl -fsSL -o "$DEB" "$URL" || die "download failed: $URL"
[ -s "$DEB" ] || die "downloaded package is empty: $DEB"

echo "installing tilawah + audio deps..."
export DEBIAN_FRONTEND=noninteractive
sudo -E apt-get update -qq || die "apt-get update failed"
# apt-get install resolves the .deb's Recommends (mpv, yt-dlp, ffmpeg) only if
# they are available; name them explicitly so a missing one is visible here.
sudo -E apt-get install -y -qq "$DEB" mpv yt-dlp ffmpeg \
  || die "apt-get install failed. Try: sudo apt-get install -y '$DEB'"

echo ""
echo "done - type: tilawah"
