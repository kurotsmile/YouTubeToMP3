# YouTube to MP3 Tool

YouTube to MP3 Tool is a lightweight desktop utility that helps you download YouTube thumbnails and convert YouTube videos to MP3 with a simple GUI. It is designed for quick local use, with one-click launcher scripts for macOS and Windows, plus a macOS app builder for easier packaging.

This project provides a simple desktop GUI tool for:

- downloading a YouTube thumbnail image
- converting a YouTube video to MP3
- running a one-click create flow for both thumbnail and MP3
- packaging the tool as a macOS `.app`

## Main Files

- `tool.py`: the Tkinter GUI application
- `run_tool.command`: launches the tool and installs missing Python packages if needed
- `build_macos_app.command`: builds a macOS `.app` bundle with PyInstaller
- `assets/app_icon.png`: app icon source image

## Features

- Enter a YouTube link manually
- Preview the thumbnail in a small 100x100 box
- Run `Run Create` to download the thumbnail and MP3 together
- Download the thumbnail image
- Download and convert audio to MP3
- Choose and open the output folder
- Delete the output folder from the GUI

## Run the Tool

Double-click:

- `run_tool.command`

Or run from Terminal:

```bash
cd /Users/rot/Desktop/YouTubeToMP3
./run_tool.command
```

## Build the macOS App

Double-click:

- `build_macos_app.command`

Or run from Terminal:

```bash
cd /Users/rot/Desktop/YouTubeToMP3
./build_macos_app.command
```

The built app will be created at:

```bash
/Users/rot/Desktop/YouTubeToMP3/dist/YouTubeToMP3.app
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
- The build script creates the `.icns` icon automatically from the PNG icon.
- If macOS blocks the app on first launch, right-click the app and choose `Open`.
