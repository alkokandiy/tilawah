#!/bin/sh
# Build a real installable .deb without needing debhelper (works anywhere
# dpkg-deb exists). Output: tilawah_<version>-1_all.deb in the project root.
#
# This is the ONE builder. .github/workflows/release.yml calls this script, and
# the APT repository indexes the exact file it produced - see the comment in
# that workflow about why there must not be a second, divergent build path.
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VER="$(python3 -c "import sys; sys.path.insert(0,'$ROOT'); import tilawah; print(tilawah.__version__)")"
[ -n "$VER" ] || { echo "could not read tilawah.__version__" >&2; exit 1; }
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

PKG="$STAGE/tilawah"
mkdir -p "$PKG/DEBIAN" "$PKG/usr/bin" "$PKG/usr/share/tilawah" \
         "$PKG/usr/share/man/man1" "$PKG/usr/share/doc/tilawah"

cp "$ROOT/packaging/control" "$PKG/DEBIAN/control"
sed -i "s/^Version:.*/Version: $VER-1/" "$PKG/DEBIAN/control"
# `sed -i` exits 0 whether or not it matched anything, so a renamed or reworded
# Version: line would silently leave the placeholder (0-1) in place and publish
# a package APT can never upgrade. Assert the substitution actually happened.
BUILT_VER="$(awk -F': *' '/^Version:/ {print $2; exit}' "$PKG/DEBIAN/control")"
if [ "$BUILT_VER" != "$VER-1" ]; then
  echo "control Version is '$BUILT_VER', expected '$VER-1'" >&2
  echo "(packaging/control's Version: line did not get patched - check it)" >&2
  exit 1
fi

cp -r "$ROOT/tilawah" "$PKG/usr/share/tilawah/tilawah"
find "$PKG/usr/share/tilawah" -name __pycache__ -type d -exec rm -rf {} + 2>/dev/null || true

cat > "$PKG/usr/bin/tilawah" <<'EOF'
#!/bin/sh
exec python3 -c "import sys; sys.path.insert(0, '/usr/share/tilawah'); from tilawah.cli import main; raise SystemExit(main())" "$@"
EOF
chmod 755 "$PKG/usr/bin/tilawah"

# Stamp the man page's .TH version from tilawah/__init__.py rather than
# shipping whatever literal is checked in; the checked-in placeholder went
# stale at 1.0.0 while the code reached 1.8.7.
MAN="$STAGE/tilawah.1"
sed "s/\"tilawah [0-9][^\"]*\"/\"tilawah $VER\"/" "$ROOT/packaging/tilawah.1" > "$MAN"
grep -q "\"tilawah $VER\"" "$MAN" || {
  echo "could not stamp version into packaging/tilawah.1 (.TH line changed?)" >&2
  exit 1
}
gzip -9c "$MAN" > "$PKG/usr/share/man/man1/tilawah.1.gz"

cp "$ROOT/LICENSE" "$PKG/usr/share/doc/tilawah/copyright"
cp "$ROOT/README.md" "$ROOT/DECISIONS.md" "$PKG/usr/share/doc/tilawah/"

OUT="$ROOT/tilawah_${VER}-1_all.deb"
dpkg-deb --root-owner-group --build "$PKG" "$OUT" >/dev/null

# Final gate: read the version back out of the finished archive, not out of the
# staging tree, so what ships is what was asserted.
PKG_VER="$(dpkg-deb -f "$OUT" Version)"
if [ "$PKG_VER" != "$VER-1" ]; then
  echo "built package reports Version '$PKG_VER', expected '$VER-1'" >&2
  exit 1
fi

echo "built: $OUT"
dpkg-deb -f "$OUT" Package Version Architecture Depends
