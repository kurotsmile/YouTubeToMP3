# YouTube to MP3 Tool

YouTube to MP3 Tool is a lightweight desktop utility that helps you download YouTube thumbnails and convert YouTube videos to MP3 with a simple GUI. It is designed for quick local use, with one-click launcher scripts for macOS and Windows, plus a macOS app builder for easier packaging.

This project provides a simple desktop GUI tool for:

- downloading a YouTube thumbnail image
- converting a YouTube video to MP3
- packaging the tool as a macOS `.app`

## Main Files

- `tool.py`: the Tkinter GUI application
- `run_tool.command`: launches the tool and installs missing Python packages if needed
- `build_macos_app.command`: builds a macOS `.app` bundle with PyInstaller
- `icon.png`: app icon source image used by the macOS build command

## Features

- Enter a YouTube link manually
- Preview the thumbnail in a small 100x100 box
- Download the thumbnail image
- Download and convert audio to MP3
- Choose and open the output folder
- Delete the output folder from the GUI

## Run the Tool

Double-click:

- `run_tool.command`

Or run from Terminal:

```bash
cd /path/to/YouTubeToMP3
./run_tool.command
```

## Build the macOS App

Double-click:

- `build_macos_app.command`

Or run from Terminal:

```bash
cd /path/to/YouTubeToMP3
./build_macos_app.command
```

The built app will be created at:

```bash
dist/YouTubeToMP3.app
```

## Requirements

- macOS
- Python 3
- `ffmpeg` for MP3 conversion

Install `ffmpeg` with Homebrew if needed:

```bash
brew install ffmpeg
```

## Notes

- The launcher script creates and uses a local `.venv` when needed.
- The macOS launcher and `.app` automatically check the standard Homebrew and MacPorts locations for `ffmpeg`.
- The build script creates `assets/app_icon.icns` automatically from `icon.png`.
- If macOS blocks the app on first launch, right-click the app and choose `Open`.
