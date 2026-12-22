#!/bin/sh
# Publish Tilawah as a trivial APT repo you can host anywhere static
# (GitHub Pages, Nginx, S3). Produces apt-repo/ with the .deb + indexes.
#
#   sh packaging/publish-apt.sh
#   # upload apt-repo/ to https://YOUR-HOST/tilawah-apt/
#   # clients run:
#   echo "deb [trusted=yes] https://YOUR-HOST/tilawah-apt/ ./" \
#     | sudo tee /etc/apt/sources.list.d/tilawah.list
#   sudo apt update && sudo apt install tilawah
#
# For a SIGNED repo (no [trusted=yes] needed), set TILAWAH_GPG_KEY to your
# key id and have passphrase-less signing or gpg-agent ready:
#   TILAWAH_GPG_KEY=ABCDEF12 sh packaging/publish-apt.sh
#
# NOTE: this is the LOCAL path, for serving the repo yourself. The release
# pipeline does not call this script: .github/workflows/release.yml downloads
# the .deb it already built and tested from the GitHub release and indexes that
# exact file, so the package in the repository is always the package that was
# tested. Keep the two in step if you change the index layout here.
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
sh "$ROOT/packaging/build-deb.sh" >/dev/null
VER="$(python3 -c "import sys; sys.path.insert(0,'$ROOT'); import tilawah; print(tilawah.__version__)")"
DEB="$ROOT/tilawah_${VER}-1_all.deb"
[ -f "$DEB" ] || { echo "build-deb.sh produced no $DEB" >&2; exit 1; }

REPO="$ROOT/apt-repo"
mkdir -p "$REPO"
# Only the version just built. The old `cp "$ROOT"/tilawah_*.deb` also swept up
# every stale .deb left in the project root from earlier builds and published
# them all.
rm -f "$REPO"/tilawah_*.deb "$REPO"/Packages "$REPO"/Packages.gz \
      "$REPO"/Release "$REPO"/Release.gpg "$REPO"/InRelease
cp "$DEB" "$REPO/"

(cd "$REPO" && dpkg-scanpackages --multiversion . /dev/null > Packages)
gzip -9kf "$REPO/Packages"
grep -q "^Version: $VER-1\$" "$REPO/Packages" || {
  echo "Packages does not advertise $VER-1" >&2; cat "$REPO/Packages" >&2; exit 1; }

cat > "$REPO/apt-release.conf" <<'EOF'
APT::FTPArchive::Release::Origin "Tilawah";
APT::FTPArchive::Release::Label "Tilawah";
APT::FTPArchive::Release::Suite "stable";
APT::FTPArchive::Release::Codename "tilawah";
APT::FTPArchive::Release::Architectures "all";
APT::FTPArchive::Release::Components "./";
APT::FTPArchive::Release::Description "Tilawah terminal Qur'an player";
EOF
(cd "$REPO" && apt-ftparchive -c apt-release.conf release . > Release)
rm -f "$REPO/apt-release.conf"

cp "$ROOT/packaging/install.sh" "$REPO/install.sh"
# GitHub Pages runs Jekyll unless this file exists, and Jekyll does not serve an
# APT repository byte-for-byte.
touch "$REPO/.nojekyll"

if [ -n "${TILAWAH_GPG_KEY:-}" ]; then
  gpg --default-key "$TILAWAH_GPG_KEY" --clearsign -o "$REPO/InRelease" "$REPO/Release"
  gpg --default-key "$TILAWAH_GPG_KEY" -abs -o "$REPO/Release.gpg" "$REPO/Release"
  echo "signed: InRelease + Release.gpg"
else
  echo "unsigned repo (clients use [trusted=yes]; set TILAWAH_GPG_KEY to sign)"
fi
ls -la "$REPO"
