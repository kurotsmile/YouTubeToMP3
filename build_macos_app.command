#!/bin/bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

APP_NAME="YouTubeToMP3"
VENV_DIR="$SCRIPT_DIR/.venv"
PYTHON_BIN="$VENV_DIR/bin/python"
SOURCE_FILE="$SCRIPT_DIR/tool.py"
SOURCE_ICON="$SCRIPT_DIR/icon.png"
ASSETS_DIR="$SCRIPT_DIR/assets"
ICNS_ICON="$ASSETS_DIR/app_icon.icns"
APP_BUNDLE="$SCRIPT_DIR/dist/$APP_NAME.app"

print_header() {
  echo
  echo "=================================================="
  echo "$1"
  echo "=================================================="
}

fail_and_wait() {
  echo
  echo "Error: $1"
  echo
  read -r -p "Press Enter to close this window..."
  exit 1
}

has_module() {
  local python_bin="$1"
  local module_name="$2"
  "$python_bin" -c "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('$module_name') else 1)" >/dev/null 2>&1
}

if [ ! -f "$SOURCE_FILE" ]; then
  fail_and_wait "Could not find $SOURCE_FILE"
fi

if [ ! -f "$SOURCE_ICON" ]; then
  fail_and_wait "Could not find icon file $SOURCE_ICON"
fi

if ! command -v python3 >/dev/null 2>&1; then
  fail_and_wait "python3 is not installed. Please install Python 3 first."
fi

print_header "Preparing build environment"
echo "Project folder: $SCRIPT_DIR"

if [ ! -x "$PYTHON_BIN" ]; then
  python3 -m venv "$VENV_DIR" || fail_and_wait "Could not create the .venv environment"
fi

"$PYTHON_BIN" -m ensurepip --upgrade >/dev/null 2>&1 || true
"$PYTHON_BIN" -m pip install --upgrade pip || fail_and_wait "Could not upgrade pip"

REQUIRED_PACKAGES=()
if ! has_module "$PYTHON_BIN" "PIL"; then
  REQUIRED_PACKAGES+=("pillow")
fi
if ! has_module "$PYTHON_BIN" "yt_dlp"; then
  REQUIRED_PACKAGES+=("yt-dlp")
fi
if ! has_module "$PYTHON_BIN" "certifi"; then
  REQUIRED_PACKAGES+=("certifi")
fi
if ! has_module "$PYTHON_BIN" "PyInstaller"; then
  REQUIRED_PACKAGES+=("pyinstaller")
fi

if [ "${#REQUIRED_PACKAGES[@]}" -gt 0 ]; then
  print_header "Installing build packages"
  echo "Will install: ${REQUIRED_PACKAGES[*]}"
  "$PYTHON_BIN" -m pip install "${REQUIRED_PACKAGES[@]}" || fail_and_wait "Could not install build packages"
else
  echo "Build packages are ready."
fi

print_header "Updating yt-dlp"
"$PYTHON_BIN" -m pip install --upgrade yt-dlp || fail_and_wait "Could not update yt-dlp"

print_header "Creating macOS icon from icon.png"
mkdir -p "$ASSETS_DIR"
"$PYTHON_BIN" - <<PY || fail_and_wait "Could not create $ICNS_ICON"
from pathlib import Path
from PIL import Image

source_path = Path(r"$SOURCE_ICON")
target_path = Path(r"$ICNS_ICON")

image = Image.open(source_path).convert("RGBA")
size = min(image.size)
left = (image.width - size) // 2
top = (image.height - size) // 2
image = image.crop((left, top, left + size, top + size)).resize((1024, 1024), Image.Resampling.LANCZOS)
image.save(target_path, format="ICNS")
PY

print_header "Building macOS app"
rm -rf "$SCRIPT_DIR/build" "$APP_BUNDLE"

"$PYTHON_BIN" -m PyInstaller \
  --noconfirm \
  --clean \
  --specpath "$SCRIPT_DIR/build/spec" \
  --windowed \
  --name "$APP_NAME" \
  --icon "$ICNS_ICON" \
  --hidden-import "PIL._tkinter_finder" \
  --collect-data "certifi" \
  "$SOURCE_FILE" || fail_and_wait "PyInstaller build failed"

if command -v codesign >/dev/null 2>&1; then
  print_header "Ad-hoc signing app"
  codesign --force --deep --sign - "$APP_BUNDLE" >/dev/null 2>&1 || true
fi

print_header "Build completed"
echo "App bundle: $APP_BUNDLE"
echo "Icon source: $SOURCE_ICON"
echo "Icon file:   $ICNS_ICON"
echo
read -r -p "Press Enter to close this window..."
