#!/bin/bash

set -u

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR" || exit 1

# Finder/Terminal launch services may not include Homebrew in PATH.
# Add the standard macOS package-manager locations before dependency checks.
export PATH="/opt/homebrew/bin:/usr/local/bin:/opt/local/bin:$PATH"

VENV_DIR="$SCRIPT_DIR/.venv"
TOOL_FILE="$SCRIPT_DIR/tool.py"
LOG_FILE="$SCRIPT_DIR/run_tool.log"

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

if [ ! -f "$TOOL_FILE" ]; then
  fail_and_wait "Could not find file $TOOL_FILE"
fi

if ! command -v python3 >/dev/null 2>&1; then
  fail_and_wait "python3 is not installed. Please install Python 3 first."
fi

print_header "Starting YouTube Image + MP3 Downloader"
echo "Project folder: $SCRIPT_DIR"

if [ ! -d "$VENV_DIR" ]; then
  print_header "Creating .venv environment"
  python3 -m venv "$VENV_DIR" || fail_and_wait "Could not create the .venv environment"
fi

# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate" || fail_and_wait "Could not activate .venv"

print_header "Checking pip"
python -m ensurepip --upgrade >/dev/null 2>&1
python -m pip install --upgrade pip || fail_and_wait "Could not upgrade pip"

print_header "Checking Python packages"
MISSING_PACKAGES=()

check_module() {
  local module_name="$1"
  if ! python -c "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('$module_name') else 1)"; then
    return 1
  fi
  return 0
}

if ! python -c "import tkinter" >/dev/null 2>&1; then
  fail_and_wait "This Python installation does not include tkinter. Please install a Python build with Tk support."
fi

if ! check_module "PIL"; then
  MISSING_PACKAGES+=("pillow")
fi

if ! check_module "yt_dlp"; then
  MISSING_PACKAGES+=("yt-dlp")
fi

if ! check_module "certifi"; then
  MISSING_PACKAGES+=("certifi")
fi

if [ "${#MISSING_PACKAGES[@]}" -gt 0 ]; then
  print_header "Installing missing packages"
  echo "Will install: ${MISSING_PACKAGES[*]}"
  python -m pip install "${MISSING_PACKAGES[@]}" || fail_and_wait "Package installation failed"
else
  echo "All Python packages are ready."
fi

print_header "Updating yt-dlp"
python -m pip install --upgrade yt-dlp || fail_and_wait "Could not update yt-dlp"

if ! command -v ffmpeg >/dev/null 2>&1; then
  print_header "ffmpeg Warning"
  echo "ffmpeg was not found in PATH."
  echo "You can still open the GUI and download thumbnails."
  echo "To convert to MP3, install ffmpeg with Homebrew:"
  echo "  brew install ffmpeg"
else
  echo "ffmpeg is ready."
fi

print_header "Opening application"
nohup "$VENV_DIR/bin/python" "$TOOL_FILE" >"$LOG_FILE" 2>&1 &

CURRENT_TTY="$(tty 2>/dev/null || true)"

osascript >/dev/null 2>&1 <<APPLESCRIPT &
delay 1
tell application "Terminal"
  set targetTty to "$CURRENT_TTY"
  if targetTty is not "" then
    repeat with w in windows
      repeat with t in tabs of w
        try
          if (tty of t is targetTty) and (busy of t is false) then
            close w saving no
            return
          end if
        end try
      end repeat
    end repeat
  end if

  if (count of windows) > 0 then
    try
      if busy of selected tab of front window is false then
        close front window saving no
      end if
    end try
  end if
end tell
APPLESCRIPT

exit 0
