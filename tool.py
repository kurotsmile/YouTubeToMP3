import io
import queue
import re
import shutil
import ssl
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Any

try:
    from PIL import Image, ImageTk
except ImportError:  # pragma: no cover - Pillow is optional at runtime
    Image = None
    ImageTk = None

try:
    import yt_dlp
except ImportError:  # pragma: no cover - yt_dlp is optional at runtime
    yt_dlp = None

try:
    import certifi
except ImportError:  # pragma: no cover - certifi is optional at runtime
    certifi = None


APP_TITLE = "YouTube Image + MP3 Downloader"
DEFAULT_LINK = ""


def sanitize_filename(value: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]+', "_", value.strip())
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned[:150] or "youtube_file"


def strip_ansi_codes(message: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", message)


def extract_video_id(url: str) -> str | None:
    if not url:
        return None

    parsed = urllib.parse.urlparse(url.strip())
    host = parsed.netloc.lower()

    if "youtu.be" in host:
        return parsed.path.strip("/") or None

    if "youtube.com" in host or "music.youtube.com" in host:
        if parsed.path == "/watch":
            return urllib.parse.parse_qs(parsed.query).get("v", [None])[0]
        if parsed.path.startswith("/shorts/") or parsed.path.startswith("/embed/"):
            parts = [part for part in parsed.path.split("/") if part]
            return parts[-1] if parts else None

    return None


def build_thumbnail_url(video_id: str) -> str:
    return f"https://i.ytimg.com/vi/{video_id}/maxresdefault.jpg"


def build_ssl_context() -> ssl.SSLContext:
    if certifi is not None:
        return ssl.create_default_context(cafile=certifi.where())
    return ssl.create_default_context()


def fetch_url_bytes(url: str) -> bytes:
    context = build_ssl_context()
    with urllib.request.urlopen(url, timeout=20, context=context) as response:
        return response.read()


class YouTubeToolGUI:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("760x640")
        self.root.minsize(720, 560)

        self.message_queue: queue.Queue[tuple[str, Any]] = queue.Queue()
        self.preview_image = None

        self.link_var = tk.StringVar(value=DEFAULT_LINK)
        self.output_dir = tk.StringVar(value=str(Path.cwd() / "downloads"))
        self.status_var = tk.StringVar(value="Ready.")

        self._build_ui()
        Path(self.output_dir.get()).mkdir(parents=True, exist_ok=True)
        self._poll_queue()

    def _build_ui(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)

        main = ttk.Frame(self.root, padding=16)
        main.grid(sticky="nsew")
        main.columnconfigure(0, weight=1)
        main.rowconfigure(5, weight=1)

        title = ttk.Label(
            main,
            text="Download Thumbnail and Convert YouTube to MP3",
            font=("Helvetica", 18, "bold"),
        )
        title.grid(row=0, column=0, sticky="w")

        subtitle = ttk.Label(
            main,
            text="Enter a YouTube video link, choose an output folder, then preview or create the thumbnail and MP3.",
        )
        subtitle.grid(row=1, column=0, sticky="w", pady=(4, 16))

        link_frame = ttk.LabelFrame(main, text="YouTube Link", padding=12)
        link_frame.grid(row=2, column=0, sticky="ew")
        link_frame.columnconfigure(0, weight=1)

        link_entry = ttk.Entry(link_frame, textvariable=self.link_var)
        link_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        link_entry.bind("<Return>", lambda _: self.load_thumbnail_preview())

        paste_button = ttk.Button(
            link_frame,
            text="Paste",
            command=self.paste_youtube_link,
        )
        paste_button.grid(row=0, column=1, sticky="ew", padx=(0, 8))

        preview_button = ttk.Button(
            link_frame,
            text="Preview Image",
            command=self.load_thumbnail_preview,
        )
        preview_button.grid(row=0, column=2, sticky="ew")

        dir_frame = ttk.LabelFrame(main, text="Output Folder", padding=12)
        dir_frame.grid(row=3, column=0, sticky="ew", pady=(12, 0))
        dir_frame.columnconfigure(0, weight=1)

        dir_entry = ttk.Entry(dir_frame, textvariable=self.output_dir)
        dir_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        browse_button = ttk.Button(
            dir_frame,
            text="Choose Folder",
            command=self.choose_output_dir,
        )
        browse_button.grid(row=0, column=1, sticky="ew")

        action_frame = ttk.Frame(main, padding=(0, 14, 0, 14))
        action_frame.grid(row=4, column=0, sticky="ew")
        action_frame.columnconfigure((0, 1, 2), weight=1)

        ttk.Button(
            action_frame,
            text="Run Create",
            command=self.run_create,
        ).grid(row=0, column=0, sticky="ew", padx=(0, 8))

        ttk.Button(
            action_frame,
            text="Download Thumbnail",
            command=self.download_thumbnail,
        ).grid(row=0, column=1, sticky="ew", padx=8)

        ttk.Button(
            action_frame,
            text="Download and Convert MP3",
            command=self.download_mp3,
        ).grid(row=0, column=2, sticky="ew", padx=(8, 0))

        ttk.Button(
            action_frame,
            text="Open Output Folder",
            command=self.open_output_dir,
        ).grid(row=1, column=0, sticky="ew", padx=(0, 8), pady=(8, 0))

        ttk.Button(
            action_frame,
            text="Delete Output Folder",
            command=self.delete_output_dir,
        ).grid(row=1, column=1, columnspan=2, sticky="ew", padx=(8, 0), pady=(8, 0))

        preview_frame = ttk.LabelFrame(main, text="Thumbnail Preview", padding=12)
        preview_frame.grid(row=5, column=0, sticky="nsew")
        preview_frame.columnconfigure(0, weight=1)
        preview_frame.rowconfigure(0, weight=1)

        preview_box = tk.Frame(preview_frame, width=100, height=100, bg="#f3f3f3", bd=1, relief="solid")
        preview_box.grid(row=0, column=0)
        preview_box.grid_propagate(False)

        self.preview_label = tk.Label(
            preview_box,
            text="100x100",
            anchor="center",
            justify="center",
            bg="#f3f3f3",
        )
        self.preview_label.place(relx=0.5, rely=0.5, anchor="center", width=100, height=100)

        log_frame = ttk.LabelFrame(main, text="Log", padding=12)
        log_frame.grid(row=6, column=0, sticky="nsew", pady=(12, 0))
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)

        self.log_text = tk.Text(log_frame, height=10, wrap="word", state="disabled")
        self.log_text.grid(row=0, column=0, sticky="nsew")

        status = ttk.Label(main, textvariable=self.status_var)
        status.grid(row=7, column=0, sticky="w", pady=(10, 0))

    def choose_output_dir(self) -> None:
        selected = filedialog.askdirectory(initialdir=self.output_dir.get() or str(Path.cwd()))
        if selected:
            self.output_dir.set(selected)
            self.log(f"Selected output folder: {selected}")

    def paste_youtube_link(self) -> None:
        try:
            clipboard_text = self.root.clipboard_get().strip()
        except tk.TclError:
            messagebox.showwarning("Clipboard Empty", "There is no text available in the clipboard.")
            return

        if not clipboard_text:
            messagebox.showwarning("Clipboard Empty", "There is no text available in the clipboard.")
            return

        self.link_var.set(clipboard_text)
        self.status_var.set("YouTube link pasted from clipboard.")
        self.log("Pasted YouTube link from clipboard.")

    def open_output_dir(self) -> None:
        output_path = Path(self.output_dir.get()).expanduser()
        output_path.mkdir(parents=True, exist_ok=True)
        try:
            import subprocess

            subprocess.Popen(["open", str(output_path)])
        except Exception as exc:  # pragma: no cover - OS specific
            messagebox.showerror("Cannot Open Folder", str(exc))

    def delete_output_dir(self) -> None:
        output_path = Path(self.output_dir.get()).expanduser().resolve()

        protected_paths = {
            Path("/").resolve(),
            Path.home().resolve(),
            Path.cwd().resolve(),
        }
        if output_path in protected_paths:
            messagebox.showerror(
                "Cannot Delete",
                f"This is a protected folder and cannot be deleted:\n\n{output_path}",
            )
            self.log(f"Blocked deletion of protected folder: {output_path}")
            return

        if not output_path.exists():
            messagebox.showinfo(
                "Folder Not Found",
                f"Output folder not found:\n\n{output_path}",
            )
            return

        if not output_path.is_dir():
            messagebox.showerror(
                "Invalid Path",
                f"The current path is not a folder:\n\n{output_path}",
            )
            return

        confirmed = messagebox.askyesno(
            "Confirm Deletion",
            "This will delete all files inside the folder and the folder itself.\n\n"
            f"Folder to delete:\n{output_path}\n\n"
            "Are you sure you want to continue?",
            icon="warning",
        )
        if not confirmed:
            self.log("Output folder deletion canceled.")
            return

        try:
            shutil.rmtree(output_path)
            self.status_var.set("Output folder deleted.")
            self.log(f"Deleted output folder: {output_path}")
        except Exception as exc:
            messagebox.showerror("Delete Failed", str(exc))
            self.log(f"Error deleting output folder: {exc}")

    def validate_inputs(self) -> tuple[str, str, str]:
        url = self.link_var.get().strip()
        if not url:
            raise ValueError("Please enter a YouTube link.")

        video_id = extract_video_id(url)
        if not video_id:
            raise ValueError("Could not read the video ID from the YouTube link.")

        output_path = Path(self.output_dir.get()).expanduser()
        output_path.mkdir(parents=True, exist_ok=True)
        return url, video_id, str(output_path)

    def run_in_thread(self, target, *, busy_text: str) -> None:
        worker = threading.Thread(target=target, daemon=True)
        self.status_var.set(busy_text)
        worker.start()

    def log(self, message: str) -> None:
        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"{message}\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def post_log(self, message: str) -> None:
        self.message_queue.put(("log", message))

    def post_status(self, message: str) -> None:
        self.message_queue.put(("status", message))

    def post_error(self, message: str) -> None:
        self.message_queue.put(("error", strip_ansi_codes(message)))

    def _poll_queue(self) -> None:
        while not self.message_queue.empty():
            kind, message = self.message_queue.get()
            if kind == "preview":
                self.handle_preview_message(message)
            elif kind == "log":
                self.log(message)
            elif kind == "status":
                self.status_var.set(message)
            elif kind == "error":
                self.status_var.set("An error occurred.")
                messagebox.showerror("Error", message)
                self.log(f"Error: {message}")
        self.root.after(150, self._poll_queue)

    def load_thumbnail_preview(self) -> None:
        try:
            _, video_id, _ = self.validate_inputs()
        except ValueError as exc:
            messagebox.showwarning("Missing Information", str(exc))
            return

        def task() -> None:
            self.post_log("Loading thumbnail preview...")
            try:
                image = self.fetch_thumbnail_image(video_id)
                self.message_queue.put(("preview", image))
                self.post_status("Thumbnail preview loaded.")
                self.post_log("Thumbnail preview updated.")
            except Exception as exc:
                self.post_error(str(exc))

        self.run_in_thread(task, busy_text="Loading thumbnail preview...")

    def fetch_thumbnail_image(self, video_id: str):
        if Image is None or ImageTk is None:
            raise RuntimeError("Pillow is missing. Install it with: pip install pillow")

        thumbnail_url = build_thumbnail_url(video_id)
        try:
            raw = fetch_url_bytes(thumbnail_url)
        except urllib.error.HTTPError:
            fallback_url = f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
            raw = fetch_url_bytes(fallback_url)

        image = Image.open(io.BytesIO(raw)).convert("RGB")
        image.thumbnail((100, 100))

        canvas = Image.new("RGB", (100, 100), color="#f3f3f3")
        offset_x = (100 - image.width) // 2
        offset_y = (100 - image.height) // 2
        canvas.paste(image, (offset_x, offset_y))
        return ImageTk.PhotoImage(canvas)

    def download_thumbnail(self) -> None:
        try:
            url, video_id, output_dir = self.validate_inputs()
        except ValueError as exc:
            messagebox.showwarning("Missing Information", str(exc))
            return

        def task() -> None:
            self.post_log(f"Starting thumbnail download from: {url}")
            try:
                filename = self.resolve_video_title(url, video_id)
                destination = Path(output_dir) / f"{sanitize_filename(filename)}.jpg"
                self.save_thumbnail(video_id, destination)
                self.post_status("Thumbnail downloaded successfully.")
                self.post_log(f"Saved image: {destination}")
            except Exception as exc:
                self.post_error(str(exc))

        self.run_in_thread(task, busy_text="Downloading thumbnail...")

    def save_thumbnail(self, video_id: str, destination: Path) -> None:
        thumbnail_url = build_thumbnail_url(video_id)
        try:
            raw = fetch_url_bytes(thumbnail_url)
        except urllib.error.HTTPError:
            thumbnail_url = f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
            raw = fetch_url_bytes(thumbnail_url)

        destination.write_bytes(raw)

    def resolve_video_title(self, url: str, video_id: str) -> str:
        if yt_dlp is None:
            return f"youtube_{video_id}"

        options = {
            "quiet": True,
            "skip_download": True,
            "no_warnings": True,
            "nocheckcertificate": True,
        }
        try:
            with yt_dlp.YoutubeDL(options) as ydl:
                info = ydl.extract_info(url, download=False)
            return info.get("title") or f"youtube_{video_id}"
        except Exception as exc:
            self.post_log(
                "Could not get the video title via yt-dlp, so the thumbnail will be saved using the video ID. "
                f"Details: {strip_ansi_codes(str(exc))}"
            )
            return f"youtube_{video_id}"

    def ensure_mp3_dependencies(self) -> bool:
        if yt_dlp is None:
            messagebox.showerror(
                "Missing yt-dlp",
                "The yt-dlp package was not found.\nInstall it with:\n\npip install yt-dlp",
            )
            self.log("Cannot download MP3 because yt-dlp is not installed.")
            return False

        if shutil.which("ffmpeg") is None:
            messagebox.showerror(
                "Missing ffmpeg",
                "`ffmpeg` was not found in PATH.\nPlease install ffmpeg to convert to MP3.",
            )
            self.log("Cannot download MP3 because ffmpeg is not available in PATH.")
            return False

        return True

    def download_mp3(self) -> None:
        try:
            url, video_id, output_dir = self.validate_inputs()
        except ValueError as exc:
            messagebox.showwarning("Missing Information", str(exc))
            return

        if not self.ensure_mp3_dependencies():
            return

        def task() -> None:
            self.post_log(f"Starting MP3 download and conversion from: {url}")
            try:
                self.convert_youtube_to_mp3(url, output_dir)
                self.post_status("MP3 downloaded and converted successfully.")
                self.post_log(f"Completed MP3 for video ID: {video_id}")
            except Exception as exc:
                self.post_error(str(exc))

        self.run_in_thread(task, busy_text="Downloading and converting MP3...")

    def run_create(self) -> None:
        try:
            url, video_id, output_dir = self.validate_inputs()
        except ValueError as exc:
            messagebox.showwarning("Missing Information", str(exc))
            return

        if not self.ensure_mp3_dependencies():
            return

        def task() -> None:
            self.post_log(f"Starting full create flow for: {url}")
            try:
                filename = self.resolve_video_title(url, video_id)
                destination = Path(output_dir) / f"{sanitize_filename(filename)}.jpg"
                self.save_thumbnail(video_id, destination)
                self.post_log(f"Saved image: {destination}")
                self.post_log("Thumbnail download completed. Starting MP3 conversion...")
                self.convert_youtube_to_mp3(url, output_dir)
                self.post_status("Run Create completed successfully.")
                self.post_log(f"Completed MP3 for video ID: {video_id}")
            except Exception as exc:
                self.post_error(str(exc))

        self.run_in_thread(task, busy_text="Running full create flow...")

    def convert_youtube_to_mp3(self, url: str, output_dir: str) -> None:
        options = {
            "format": "bestaudio/best",
            "outtmpl": str(Path(output_dir) / "%(title)s.%(ext)s"),
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "nocheckcertificate": True,
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }
            ],
        }

        with yt_dlp.YoutubeDL(options) as ydl:
            ydl.download([url])

    def handle_preview_message(self, image) -> None:
        self.preview_image = image
        self.preview_label.configure(image=image, text="")


def main() -> None:
    root = tk.Tk()
    YouTubeToolGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
