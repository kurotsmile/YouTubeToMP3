#!/bin/bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

APP_NAME="YouTubeToMP3"
VENV_DIR="$SCRIPT_DIR/.venv"
TOOL_FILE="$SCRIPT_DIR/tool.py"
ASSETS_DIR="$SCRIPT_DIR/assets"
PNG_ICON="$ASSETS_DIR/app_icon.png"
ICNS_ICON="$ASSETS_DIR/app_icon.icns"
PYINSTALLER_CONFIG_DIR="$SCRIPT_DIR/.pyinstaller"
BUILD_PYTHON=""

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

if [ ! -f "$TOOL_FILE" ]; then
  fail_and_wait "Could not find $TOOL_FILE"
fi

if [ ! -f "$PNG_ICON" ]; then
  fail_and_wait "Could not find icon file $PNG_ICON"
fi

if ! command -v python3 >/dev/null 2>&1; then
  fail_and_wait "python3 is not installed. Please install Python 3 first."
fi

print_header "Preparing build environment"
echo "Project folder: $SCRIPT_DIR"

if [ -x "$VENV_DIR/bin/python" ] && \
  has_module "$VENV_DIR/bin/python" "PyInstaller" && \
  has_module "$VENV_DIR/bin/python" "PIL" && \
  has_module "$VENV_DIR/bin/python" "yt_dlp" && \
  has_module "$VENV_DIR/bin/python" "certifi"; then
  BUILD_PYTHON="$VENV_DIR/bin/python"
elif has_module "python3" "PyInstaller" && \
  has_module "python3" "PIL" && \
  has_module "python3" "yt_dlp" && \
  has_module "python3" "certifi"; then
  BUILD_PYTHON="python3"
else
  if [ ! -d "$VENV_DIR" ]; then
    python3 -m venv "$VENV_DIR" || fail_and_wait "Could not create the .venv environment"
  fi

  BUILD_PYTHON="$VENV_DIR/bin/python"
  print_header "Installing build dependencies"
  "$BUILD_PYTHON" -m ensurepip --upgrade >/dev/null 2>&1
  "$BUILD_PYTHON" -m pip install --upgrade pip || fail_and_wait "Could not upgrade pip"
  "$BUILD_PYTHON" -m pip install pyinstaller pillow yt-dlp certifi || fail_and_wait "Could not install required build packages"
fi

print_header "Using build interpreter"
echo "$BUILD_PYTHON"

print_header "Creating macOS icon"
"$BUILD_PYTHON" - <<PY || fail_and_wait "Could not create $ICNS_ICON"
from PIL import Image

source = Image.open(r"$PNG_ICON")
source.save(r"$ICNS_ICON", format="ICNS")
PY

print_header "Building .app bundle"
mkdir -p "$PYINSTALLER_CONFIG_DIR"
export PYINSTALLER_CONFIG_DIR
"$BUILD_PYTHON" -m PyInstaller \
  --noconfirm \
  --clean \
  --windowed \
  --name "$APP_NAME" \
  --icon "$ICNS_ICON" \
  --collect-data certifi \
  --hidden-import PIL._tkinter_finder \
  "$TOOL_FILE" || fail_and_wait "PyInstaller failed to build the app"

echo
echo "Build completed successfully."
echo "App bundle: $SCRIPT_DIR/dist/$APP_NAME.app"
echo "Icon file:  $ICNS_ICON"
echo
read -r -p "Press Enter to close this window..."
