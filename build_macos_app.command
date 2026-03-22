#!/bin/bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

APP_NAME="YouTubeToMP3"
APP_BUNDLE="$SCRIPT_DIR/dist/$APP_NAME.app"
CONTENTS_DIR="$APP_BUNDLE/Contents"
MACOS_DIR="$CONTENTS_DIR/MacOS"
RESOURCES_DIR="$CONTENTS_DIR/Resources"
ASSETS_DIR="$SCRIPT_DIR/assets"
PNG_ICON="$ASSETS_DIR/app_icon.png"
ICNS_ICON="$ASSETS_DIR/app_icon.icns"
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

if [ ! -f "$PNG_ICON" ]; then
  fail_and_wait "Could not find icon file $PNG_ICON"
fi

if ! command -v python3 >/dev/null 2>&1; then
  fail_and_wait "python3 is not installed. Please install Python 3 first."
fi

print_header "Preparing build environment"
echo "Project folder: $SCRIPT_DIR"

if [ -x "$SCRIPT_DIR/.venv/bin/python" ] && has_module "$SCRIPT_DIR/.venv/bin/python" "PIL"; then
  BUILD_PYTHON="$SCRIPT_DIR/.venv/bin/python"
elif has_module "python3" "PIL"; then
  BUILD_PYTHON="python3"
else
  if [ ! -d "$SCRIPT_DIR/.venv" ]; then
    python3 -m venv "$SCRIPT_DIR/.venv" || fail_and_wait "Could not create the .venv environment"
  fi
  BUILD_PYTHON="$SCRIPT_DIR/.venv/bin/python"
  "$BUILD_PYTHON" -m ensurepip --upgrade >/dev/null 2>&1
  "$BUILD_PYTHON" -m pip install pillow || fail_and_wait "Could not install Pillow for icon generation"
fi

print_header "Using build interpreter"
echo "$BUILD_PYTHON"

print_header "Creating macOS icon"
"$BUILD_PYTHON" - <<PY || fail_and_wait "Could not create $ICNS_ICON"
from PIL import Image

source = Image.open(r"$PNG_ICON")
source.save(r"$ICNS_ICON", format="ICNS")
PY

print_header "Building launcher app bundle"
mkdir -p "$SCRIPT_DIR/dist"
rm -rf "$APP_BUNDLE"
mkdir -p "$MACOS_DIR" "$RESOURCES_DIR"

cat > "$CONTENTS_DIR/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleDevelopmentRegion</key>
  <string>en</string>
  <key>CFBundleDisplayName</key>
  <string>$APP_NAME</string>
  <key>CFBundleExecutable</key>
  <string>$APP_NAME</string>
  <key>CFBundleIconFile</key>
  <string>app_icon.icns</string>
  <key>CFBundleIdentifier</key>
  <string>com.tranthienthanh93.youtubetomp3</string>
  <key>CFBundleInfoDictionaryVersion</key>
  <string>6.0</string>
  <key>CFBundleName</key>
  <string>$APP_NAME</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>CFBundleShortVersionString</key>
  <string>1.0.0</string>
  <key>CFBundleVersion</key>
  <string>1</string>
  <key>LSMinimumSystemVersion</key>
  <string>12.0</string>
  <key>NSHighResolutionCapable</key>
  <true/>
</dict>
</plist>
PLIST

cat > "$MACOS_DIR/$APP_NAME" <<'SCRIPT'
#!/bin/bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/../../../.." && pwd)"
VENV_DIR="$PROJECT_DIR/.venv"
APP_PYTHON="$VENV_DIR/bin/python"
TOOL_FILE="$PROJECT_DIR/tool.py"
LOG_FILE="$PROJECT_DIR/run_tool.log"

alert() {
  /usr/bin/osascript -e "display alert \"$1\" message \"$2\" as critical" >/dev/null 2>&1 || true
}

find_base_python() {
  if command -v python3 >/dev/null 2>&1; then
    command -v python3
    return 0
  fi
  return 1
}

if [ ! -f "$TOOL_FILE" ]; then
  alert "Launch Failed" "Could not find tool.py next to the project."
  exit 1
fi

BASE_PYTHON="$(find_base_python || true)"
if [ -z "$BASE_PYTHON" ]; then
  alert "Python Not Found" "Please install Python 3 first."
  exit 1
fi

if [ ! -x "$APP_PYTHON" ]; then
  "$BASE_PYTHON" -m venv "$VENV_DIR" >>"$LOG_FILE" 2>&1 || {
    alert "Environment Error" "Could not create the local .venv environment."
    exit 1
  }
fi

"$APP_PYTHON" -m ensurepip --upgrade >>"$LOG_FILE" 2>&1 || true

MISSING_PACKAGES=()

check_module() {
  "$APP_PYTHON" -c "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('$1') else 1)" >/dev/null 2>&1
}

if ! check_module tkinter; then
  alert "Tkinter Missing" "This Python installation does not include tkinter."
  exit 1
fi

if ! check_module PIL; then
  MISSING_PACKAGES+=("pillow")
fi

if ! check_module yt_dlp; then
  MISSING_PACKAGES+=("yt-dlp")
fi

if ! check_module certifi; then
  MISSING_PACKAGES+=("certifi")
fi

if [ ${#MISSING_PACKAGES[@]} -gt 0 ]; then
  "$APP_PYTHON" -m pip install "${MISSING_PACKAGES[@]}" >>"$LOG_FILE" 2>&1 || {
    alert "Dependency Error" "Could not install required Python packages. See run_tool.log for details."
    exit 1
  }
fi

cd "$PROJECT_DIR"
exec "$APP_PYTHON" "$TOOL_FILE" >>"$LOG_FILE" 2>&1
SCRIPT

chmod +x "$MACOS_DIR/$APP_NAME"
cp "$ICNS_ICON" "$RESOURCES_DIR/app_icon.icns"

if command -v codesign >/dev/null 2>&1; then
  codesign --force --deep --sign - "$APP_BUNDLE" >/dev/null 2>&1 || true
fi

echo
echo "Build completed successfully."
echo "App bundle: $APP_BUNDLE"
echo "Icon file:  $ICNS_ICON"
echo
read -r -p "Press Enter to close this window..."
