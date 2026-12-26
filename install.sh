#!/bin/sh
set -eu

REPO="${VEIN_REPO:-agilajah/vein}"
INSTALL_DIR="${VEIN_INSTALL_DIR:-$HOME/.local/bin}"
VERSION="${VEIN_VERSION:-latest}"

platform="$(uname -sm)"
case "$platform" in
  "Darwin arm64") target="macos-arm64" ;;
  "Linux x86_64") target="linux-x86_64" ;;
  "Linux aarch64") target="linux-arm64" ;;
  *)
    echo "vein installer: unsupported platform '$platform'" >&2
    exit 1
    ;;
esac

tmp="$(mktemp -d)"
cleanup() {
  rm -rf "$tmp"
}
trap cleanup EXIT

if [ "$VERSION" = "latest" ]; then
  base="https://github.com/$REPO/releases/latest/download"
  tag="$(curl -fsSI "https://github.com/$REPO/releases/latest" | awk 'BEGIN{IGNORECASE=1} /^location:/{print $2}' | tr -d '\r' | sed 's#.*/tag/##')"
  if [ -z "$tag" ]; then
    echo "vein installer: could not resolve latest release tag from $REPO" >&2
    exit 1
  fi
else
  tag="$VERSION"
  base="https://github.com/$REPO/releases/download/$tag"
fi

archive="vein-${tag}-${target}.tar.gz"
echo "Downloading $archive from $base..."
curl -fsSL "$base/$archive" -o "$tmp/$archive"
curl -fsSL "$base/SHA256SUMS.txt" -o "$tmp/SHA256SUMS.txt"

(
  cd "$tmp"
  grep "  $archive\$" SHA256SUMS.txt > archive.sha256
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum -c archive.sha256
  else
    shasum -a 256 -c archive.sha256
  fi
)

mkdir -p "$tmp/extract" "$INSTALL_DIR"
tar -xzf "$tmp/$archive" -C "$tmp/extract"
chmod +x "$tmp/extract/vein"
mv "$tmp/extract/vein" "$INSTALL_DIR/vein"

echo "Installed vein to $INSTALL_DIR/vein"
"$INSTALL_DIR/vein" --version
case ":${PATH:-}:" in
  *":$INSTALL_DIR:"*) ;;
  *) echo "Add $INSTALL_DIR to your PATH: export PATH=\"$INSTALL_DIR:\$PATH\"" ;;
esac
