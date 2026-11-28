#!/usr/bin/env bash
set -euo pipefail

usage() {
    echo "Usage: $0 [linux|windows]" >&2
    exit 1
}

[[ $# -eq 1 ]] || usage

case "$1" in
    linux)   PLATFORM="manylinux2014_x86_64" ;;
    windows) PLATFORM="win_amd64" ;;
    *)       usage ;;
esac

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PLUGIN_NAME="anisotropic_kuwahara"
SRC_DIR="$ROOT/src"
VENDOR_DIR="$SRC_DIR/$PLUGIN_NAME/vendor"
DIST_DIR="$ROOT/dist"
ZIP_PATH="$DIST_DIR/${PLUGIN_NAME}-$1.zip"

PACKAGES=(
    moderngl
    numpy
    scikit-image
    numba
)

echo "==> Installing dependencies for $1 ($PLATFORM)"
rm -rf "$VENDOR_DIR"
pip install "${PACKAGES[@]}" \
    --target "$VENDOR_DIR" \
    --only-binary=:all: \
    --platform "$PLATFORM" \
    --python-version 3.13 --implementation cp

echo "==> Creating $ZIP_PATH"
mkdir -p "$DIST_DIR"
rm -f "$ZIP_PATH"
(
    cd "$SRC_DIR"
    zip -r -q -X "$ZIP_PATH" . -x "*/__pycache__/*" "*.pyc"
)

echo "==> Done: $ZIP_PATH"