import io
import json
import os
import queue
import random
import re
import shutil
import ssl
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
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
FONT_FAMILY = "Helvetica Neue"
TITLE_FONT = (FONT_FAMILY, 16, "bold")
SECTION_FONT = (FONT_FAMILY, 11, "bold")
BODY_FONT = (FONT_FAMILY, 11)
BUTTON_FONT = (FONT_FAMILY, 10, "bold")
STATUS_FONT = (FONT_FAMILY, 11, "bold")
APP_BG = "#0B1220"
PANEL_BG = "#111827"
PANEL_SOFT_BG = "#0F172A"
PANEL_BORDER = "#233047"
LEFT_PANEL_BORDER = "#304566"
RIGHT_PANEL_BORDER = "#2A3B57"
SECTION_BG = "#162033"
SECTION_BORDER = "#25324A"
ENTRY_BG = "#0E1726"
ENTRY_BORDER = "#314158"
ENTRY_BORDER_FOCUS = "#60A5FA"
TEXT_PRIMARY = "#E5EDF7"
TEXT_MUTED = "#94A3B8"
ACCENT = "#3B82F6"
ACCENT_ACTIVE = "#2563EB"
ACCENT_SOFT = "#172554"
BUTTON_BG = "#334155"
BUTTON_ACTIVE = "#475569"
DANGER_BG = "#7F1D1D"
DANGER_BG_ACTIVE = "#991B1B"
DANGER_FG = "#FEE2E2"
LOG_BG = SECTION_BG
LOG_FG = TEXT_PRIMARY
SCROLLBAR_BG = "#334155"
SCROLLBAR_ACTIVE = "#475569"
SCROLLBAR_TROUGH = "#0F172A"
PREVIEW_WIDTH = 280
PREVIEW_HEIGHT = 158
SETTINGS_FILE = Path.home() / ".youtube_to_mp3_settings.json"
MV_HISTORY_FILE = Path.home() / ".youtube_to_mp3_mv_get_history.json"
MV_MUSIC_LIMIT = 20
MV_SEARCH_QUERIES = [
    "official music video pop",
    "official music video rock",
    "official music video hip hop",
    "official music video r&b",
    "official music video edm",
    "official music video acoustic",
    "official music video vietnam",
    "latest official music video",
    "top music video official",
    "live music video official",
]
FALLBACK_MV_MUSIC = [
    ("Mark Ronson - Uptown Funk ft. Bruno Mars", "https://www.youtube.com/watch?v=OPf0YbXqDm0"),
    ("The Weeknd - Blinding Lights", "https://www.youtube.com/watch?v=4NRXx6U8ABQ"),
    ("Dua Lipa - Levitating", "https://www.youtube.com/watch?v=TUVcZfQe-Kw"),
    ("Imagine Dragons - Believer", "https://www.youtube.com/watch?v=7wtfhZwyrcc"),
    ("Adele - Rolling in the Deep", "https://www.youtube.com/watch?v=rYEDA3JcQqw"),
    ("Maroon 5 - Sugar", "https://www.youtube.com/watch?v=09R8_2nJtjg"),
    ("Ed Sheeran - Shape of You", "https://www.youtube.com/watch?v=JGwWNGJdvx8"),
    ("Sia - Chandelier", "https://www.youtube.com/watch?v=2vjPBrBU-TM"),
    ("Taylor Swift - Shake It Off", "https://www.youtube.com/watch?v=nfWlot6h_JM"),
    ("Coldplay - Hymn For The Weekend", "https://www.youtube.com/watch?v=YykjpeuMNEk"),
]


def configure_executable_path() -> None:
    """Add common package-manager bin folders for GUI-launched macOS apps.

    Applications opened from Finder do not inherit the interactive shell PATH,
    so Homebrew's ffmpeg can be installed and still be invisible to the app.
    """
    current_entries = [entry for entry in os.environ.get("PATH", "").split(os.pathsep) if entry]
    common_entries = [
        "/opt/homebrew/bin",  # Homebrew on Apple Silicon
        "/usr/local/bin",  # Homebrew on Intel Macs
        "/opt/local/bin",  # MacPorts
    ]
    path_entries = [entry for entry in common_entries if Path(entry).is_dir()]
    path_entries.extend(entry for entry in current_entries if entry not in path_entries)
    os.environ["PATH"] = os.pathsep.join(path_entries)


configure_executable_path()


def get_default_output_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path.home() / "Downloads" / "YouTubeToMP3"
    return Path(__file__).resolve().parent / "downloads"


def sanitize_filename(value: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]+', "_", value.strip())
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned[:150] or "youtube_file"


def strip_ansi_codes(message: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", message)


def format_download_error(message: str) -> str:
    cleaned = strip_ansi_codes(message)
    if "drm protected" in cleaned.lower():
        return (
            "This video is DRM protected, so the app cannot download or convert it to MP3.\n\n"
            "Try a different YouTube video that is playable without DRM protection."
        )
    return cleaned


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


def build_canonical_youtube_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def normalize_youtube_url(url: str) -> str:
    video_id = extract_video_id(url)
    if video_id:
        return build_canonical_youtube_url(video_id)
    return url.strip()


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


class ThemedScrollbar(tk.Canvas):
    def __init__(
        self,
        parent,
        *,
        command,
        track_color: str,
        thumb_color: str,
        active_thumb_color: str,
        width: int = 12,
    ) -> None:
        super().__init__(
            parent,
            width=width,
            bg=track_color,
            highlightthickness=0,
            bd=0,
            relief="flat",
            cursor="hand2",
        )
        self.command = command
        self.track_color = track_color
        self.thumb_color = thumb_color
        self.active_thumb_color = active_thumb_color
        self.first = 0.0
        self.last = 1.0
        self.drag_offset = 0.0
        self.dragging = False
        self.thumb_id = self.create_rectangle(0, 0, width, 40, fill=thumb_color, outline=thumb_color, width=0)

        self.bind("<Configure>", lambda _event: self._redraw())
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)

    def set(self, first: str, last: str) -> None:
        self.first = float(first)
        self.last = float(last)
        self._redraw()

    def _thumb_geometry(self) -> tuple[float, float, float]:
        height = max(self.winfo_height(), 1)
        pad = 2
        usable_height = max(height - (pad * 2), 1)
        visible_fraction = max(self.last - self.first, 0.0)
        thumb_height = max(usable_height * visible_fraction, 28)
        if visible_fraction >= 0.999:
            thumb_height = usable_height
        travel = max(usable_height - thumb_height, 1)
        thumb_top = pad + (travel * self.first)
        thumb_bottom = min(thumb_top + thumb_height, height - pad)
        return thumb_top, thumb_bottom, thumb_height

    def _redraw(self) -> None:
        self.configure(bg=self.track_color)
        width = max(self.winfo_width(), 1)
        pad = 2
        thumb_top, thumb_bottom, thumb_height = self._thumb_geometry()

        if self.last - self.first >= 0.999:
            self.itemconfigure(self.thumb_id, state="hidden")
            return

        self.itemconfigure(self.thumb_id, state="normal")
        self.coords(self.thumb_id, pad, thumb_top, width - pad, thumb_bottom)
        fill = self.active_thumb_color if self.dragging else self.thumb_color
        self.itemconfigure(self.thumb_id, fill=fill, outline=fill)

    def _move_thumb(self, y: float) -> None:
        height = max(self.winfo_height(), 1)
        pad = 2
        usable_height = max(height - (pad * 2), 1)
        _, _, thumb_height = self._thumb_geometry()
        max_top = max(usable_height - thumb_height, 1)
        clamped = min(max(y - pad, 0), max_top)
        fraction = clamped / max_top if max_top else 0.0
        self.command("moveto", fraction)

    def _on_press(self, event) -> None:
        if self.last - self.first >= 0.999:
            return
        thumb_top, thumb_bottom, _ = self._thumb_geometry()
        if thumb_top <= event.y <= thumb_bottom:
            self.dragging = True
            self.drag_offset = event.y - thumb_top
        else:
            self.dragging = True
            self.drag_offset = 14
            self._move_thumb(event.y - self.drag_offset)
        self._redraw()

    def _on_drag(self, event) -> None:
        if not self.dragging:
            return
        self._move_thumb(event.y - self.drag_offset)

    def _on_release(self, _event) -> None:
        self.dragging = False
        self._redraw()


class YouTubeToolGUI:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("1120x720")
        self.root.minsize(980, 620)

        self.message_queue: queue.Queue[tuple[str, Any]] = queue.Queue()
        self.preview_image = None
        self.mv_music_window = None
        self.mv_music_body = None
        self.mv_music_canvas = None
        self.current_mv_music_items: list[dict[str, str]] = []
        self.settings_path = SETTINGS_FILE
        self.mv_history_path = MV_HISTORY_FILE
        self.gotten_mv_links = self.load_gotten_mv_links()
        settings = self.load_settings()

        self.link_var = tk.StringVar(value=DEFAULT_LINK)
        self.output_dir = tk.StringVar(value=str(get_default_output_dir()))
        self.auto_delete_output = tk.BooleanVar(value=bool(settings.get("auto_delete_output_on_run", False)))
        self.download_mp3_enabled = tk.BooleanVar(value=bool(settings.get("download_mp3_enabled", True)))
        self.status_var = tk.StringVar(value="Ready.")
        self.auto_delete_output.trace_add("write", self.handle_settings_change)
        self.download_mp3_enabled.trace_add("write", self.handle_settings_change)

        self._configure_styles()
        self._build_ui()
        Path(self.output_dir.get()).mkdir(parents=True, exist_ok=True)
        self._poll_queue()

    def load_settings(self) -> dict[str, Any]:
        if not self.settings_path.exists():
            return {}

        try:
            return json.loads(self.settings_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"Could not load settings: {exc}")
            return {}

    def save_settings(self) -> None:
        payload = {
            "auto_delete_output_on_run": self.auto_delete_output.get(),
            "download_mp3_enabled": self.download_mp3_enabled.get(),
        }

        try:
            self.settings_path.write_text(
                json.dumps(payload, ensure_ascii=True, indent=2),
                encoding="utf-8",
            )
        except OSError as exc:
            self.log(f"Could not save settings: {exc}")

    def handle_settings_change(self, *_args) -> None:
        self.save_settings()

    def load_gotten_mv_links(self) -> set[str]:
        if not self.mv_history_path.exists():
            return set()

        try:
            payload = json.loads(self.mv_history_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"Could not load MV Music history: {exc}")
            return set()

        if isinstance(payload, dict):
            links = payload.get("gotten_links", [])
        elif isinstance(payload, list):
            links = payload
        else:
            links = []

        return {normalize_youtube_url(str(link)) for link in links if str(link).strip()}

    def save_gotten_mv_links(self) -> None:
        payload = {
            "gotten_links": sorted(self.gotten_mv_links),
        }

        try:
            self.mv_history_path.write_text(
                json.dumps(payload, ensure_ascii=True, indent=2),
                encoding="utf-8",
            )
        except OSError as exc:
            self.log(f"Could not save MV Music history: {exc}")

    def mark_mv_music_link_as_gotten(self, link: str) -> None:
        normalized_link = normalize_youtube_url(link)
        self.gotten_mv_links = self.load_gotten_mv_links()
        if normalized_link in self.gotten_mv_links:
            return

        self.gotten_mv_links.add(normalized_link)
        self.save_gotten_mv_links()
        self.log(f"Saved MV Music link to history database: {normalized_link}")

    def _configure_styles(self) -> None:
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        self.root.configure(bg=APP_BG)

        style.configure(".", background=APP_BG, foreground=TEXT_PRIMARY, font=BODY_FONT)
        style.configure("App.TFrame", background=APP_BG)
        style.configure(
            "Accent.TButton",
            background=ACCENT,
            foreground="#FFFFFF",
            borderwidth=0,
            padding=(16, 12),
            font=BUTTON_FONT,
        )
        style.map(
            "Accent.TButton",
            background=[("active", ACCENT_ACTIVE), ("pressed", ACCENT_ACTIVE)],
        )
        style.configure(
            "Action.TButton",
            background=BUTTON_BG,
            foreground="#FFFFFF",
            borderwidth=0,
            padding=(14, 11),
            font=BUTTON_FONT,
        )
        style.map(
            "Action.TButton",
            background=[("active", BUTTON_ACTIVE), ("pressed", BUTTON_ACTIVE)],
        )

    def _make_card(
        self,
        parent,
        *,
        bg: str,
        border_color: str,
        padx: int = 24,
        pady: int = 24,
    ) -> tk.Frame:
        card = tk.Frame(
            parent,
            bg=bg,
            highlightbackground=border_color,
            highlightthickness=1,
            bd=0,
        )
        inner = tk.Frame(card, bg=bg, padx=padx, pady=pady)
        inner.pack(fill="both", expand=True)
        return card, inner

    def _make_input(self, parent, textvariable: tk.StringVar) -> tuple[tk.Frame, tk.Entry]:
        shell = tk.Frame(
            parent,
            bg=ENTRY_BG,
            highlightthickness=1,
            highlightbackground=ENTRY_BORDER,
            highlightcolor=ENTRY_BORDER_FOCUS,
            bd=0,
        )
        entry = tk.Entry(
            shell,
            textvariable=textvariable,
            bg=ENTRY_BG,
            fg=TEXT_PRIMARY,
            insertbackground=TEXT_PRIMARY,
            relief="flat",
            bd=0,
            highlightthickness=0,
            font=BODY_FONT,
        )
        entry.pack(fill="x", expand=True, padx=14, pady=10)
        return shell, entry

    def _build_ui(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)

        main = ttk.Frame(self.root, style="App.TFrame", padding=22)
        main.grid(sticky="nsew")
        main.columnconfigure(0, weight=13)
        main.columnconfigure(1, weight=7)
        main.rowconfigure(0, weight=1)

        left_outer, left_panel = self._make_card(
            main,
            bg=PANEL_BG,
            border_color=LEFT_PANEL_BORDER,
        )
        left_outer.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        left_panel.columnconfigure(0, weight=1)

        tk.Label(
            left_panel,
            text="Create Workflow",
            bg=PANEL_BG,
            fg=TEXT_PRIMARY,
            font=TITLE_FONT,
        ).grid(row=0, column=0, sticky="w")

        link_outer, link_frame = self._make_card(
            left_panel,
            bg=SECTION_BG,
            border_color=SECTION_BORDER,
            padx=18,
            pady=18,
        )
        link_outer.grid(row=1, column=0, sticky="ew", pady=(18, 0))
        link_frame.columnconfigure(0, weight=1)
        link_frame.columnconfigure(1, weight=0)
        link_frame.columnconfigure(2, weight=0)

        tk.Label(
            link_frame,
            text="Input Link Youtube",
            bg=SECTION_BG,
            fg=TEXT_PRIMARY,
            font=SECTION_FONT,
        ).grid(row=0, column=0, columnspan=3, sticky="w")

        link_input_shell, link_entry = self._make_input(link_frame, self.link_var)
        link_input_shell.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(12, 0))
        link_entry.bind("<Return>", lambda _: self.load_thumbnail_preview())

        ttk.Button(
            link_frame,
            text="Paste",
            style="Action.TButton",
            command=self.paste_youtube_link,
        ).grid(row=2, column=1, sticky="ew", padx=(10, 10), pady=(12, 0))

        ttk.Button(
            link_frame,
            text="Copy",
            style="Action.TButton",
            command=self.copy_youtube_link,
        ).grid(row=2, column=2, sticky="ew", pady=(12, 0))

        spacer = tk.Frame(link_frame, bg=SECTION_BG, width=1)
        spacer.grid(row=2, column=0, sticky="ew", pady=(12, 0))

        dir_outer, dir_frame = self._make_card(
            left_panel,
            bg=SECTION_BG,
            border_color=SECTION_BORDER,
            padx=18,
            pady=18,
        )
        dir_outer.grid(row=2, column=0, sticky="ew", pady=(16, 0))
        dir_frame.columnconfigure(0, weight=1)
        dir_frame.columnconfigure(1, weight=0)

        tk.Label(
            dir_frame,
            text="Output Folder",
            bg=SECTION_BG,
            fg=TEXT_PRIMARY,
            font=SECTION_FONT,
        ).grid(row=0, column=0, columnspan=2, sticky="w")

        dir_input_shell, _ = self._make_input(dir_frame, self.output_dir)
        dir_input_shell.grid(
            row=1,
            column=0,
            sticky="ew",
            padx=(0, 10),
            pady=(12, 0),
        )

        ttk.Button(
            dir_frame,
            text="Browse",
            style="Action.TButton",
            command=self.choose_output_dir,
        ).grid(row=1, column=1, sticky="ew", pady=(12, 0))

        actions_outer, action_frame = self._make_card(
            left_panel,
            bg=SECTION_BG,
            border_color=SECTION_BORDER,
            padx=18,
            pady=18,
        )
        actions_outer.grid(row=3, column=0, sticky="ew", pady=(16, 0))
        action_frame.columnconfigure(0, weight=1)
        action_frame.columnconfigure(1, weight=1)

        tk.Label(
            action_frame,
            text="Actions",
            bg=SECTION_BG,
            fg=TEXT_PRIMARY,
            font=SECTION_FONT,
        ).grid(row=0, column=0, columnspan=2, sticky="w")

        ttk.Button(
            action_frame,
            text="Run Create",
            style="Accent.TButton",
            command=self.run_create,
        ).grid(row=1, column=0, columnspan=2, sticky="ew", pady=(12, 0))

        ttk.Button(
            action_frame,
            text="Download Thumbnail",
            style="Action.TButton",
            command=self.download_thumbnail,
        ).grid(row=2, column=0, sticky="ew", padx=(0, 8), pady=(12, 0))

        ttk.Button(
            action_frame,
            text="Download MP3",
            style="Action.TButton",
            command=self.download_mp3,
        ).grid(row=2, column=1, sticky="ew", padx=(8, 0), pady=(12, 0))

        ttk.Button(
            action_frame,
            text="Open Output Folder",
            style="Action.TButton",
            command=self.open_output_dir,
        ).grid(row=3, column=0, sticky="ew", padx=(0, 8), pady=(10, 0))

        ttk.Button(
            action_frame,
            text="Delete Output Folder",
            style="Action.TButton",
            command=self.delete_output_dir,
        ).grid(row=3, column=1, sticky="ew", padx=(8, 0), pady=(10, 0))

        ttk.Button(
            action_frame,
            text="List MV Music",
            style="Action.TButton",
            command=self.list_mv_music,
        ).grid(row=4, column=0, columnspan=2, sticky="ew", pady=(10, 0))

        tk.Checkbutton(
            action_frame,
            text="Download MP3",
            variable=self.download_mp3_enabled,
            bg=SECTION_BG,
            fg=TEXT_PRIMARY,
            activebackground=SECTION_BG,
            activeforeground=TEXT_PRIMARY,
            selectcolor=ENTRY_BG,
            font=BODY_FONT,
            highlightthickness=0,
            bd=0,
            anchor="w",
        ).grid(row=5, column=0, columnspan=2, sticky="w", pady=(14, 0))

        tk.Checkbutton(
            action_frame,
            text="Automatically delete when run",
            variable=self.auto_delete_output,
            bg=SECTION_BG,
            fg=TEXT_PRIMARY,
            activebackground=SECTION_BG,
            activeforeground=TEXT_PRIMARY,
            selectcolor=ENTRY_BG,
            font=BODY_FONT,
            highlightthickness=0,
            bd=0,
            anchor="w",
        ).grid(row=6, column=0, columnspan=2, sticky="w", pady=(8, 0))

        right_outer, right_panel = self._make_card(
            main,
            bg=PANEL_BG,
            border_color=RIGHT_PANEL_BORDER,
        )
        right_outer.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        right_panel.columnconfigure(0, weight=1)
        right_panel.rowconfigure(3, weight=1)

        tk.Label(
            right_panel,
            text="Preview & Activity",
            bg=PANEL_BG,
            fg=TEXT_PRIMARY,
            font=TITLE_FONT,
        ).grid(row=0, column=0, sticky="w")

        status_outer, status_card = self._make_card(
            right_panel,
            bg=ACCENT_SOFT,
            border_color=RIGHT_PANEL_BORDER,
            padx=18,
            pady=18,
        )
        status_outer.grid(row=1, column=0, sticky="ew", pady=(18, 0))
        status_card.columnconfigure(0, weight=1)

        tk.Label(
            status_card,
            text="Current Status",
            bg=ACCENT_SOFT,
            fg=TEXT_MUTED,
            font=SECTION_FONT,
        ).grid(row=0, column=0, sticky="w")

        tk.Label(
            status_card,
            textvariable=self.status_var,
            bg=ACCENT_SOFT,
            fg=TEXT_PRIMARY,
            font=STATUS_FONT,
            wraplength=360,
            justify="left",
        ).grid(row=1, column=0, sticky="w", pady=(6, 0))

        preview_outer, preview_frame = self._make_card(
            right_panel,
            bg=SECTION_BG,
            border_color=SECTION_BORDER,
            padx=18,
            pady=18,
        )
        preview_outer.grid(row=2, column=0, sticky="ew", pady=(16, 0))
        preview_frame.columnconfigure(0, weight=1)

        tk.Label(
            preview_frame,
            text="Thumbnail Preview",
            bg=SECTION_BG,
            fg=TEXT_PRIMARY,
            font=SECTION_FONT,
        ).grid(row=0, column=0, sticky="w")

        preview_box = tk.Frame(
            preview_frame,
            width=PREVIEW_WIDTH,
            height=PREVIEW_HEIGHT,
            bg=PANEL_SOFT_BG,
            highlightbackground=RIGHT_PANEL_BORDER,
            highlightthickness=1,
            bd=0,
        )
        preview_box.grid(row=1, column=0, pady=(12, 0))
        preview_box.grid_propagate(False)

        self.preview_label = tk.Label(
            preview_box,
            text=f"Thumbnail preview\n{PREVIEW_WIDTH} x {PREVIEW_HEIGHT}",
            anchor="center",
            justify="center",
            bg=PANEL_SOFT_BG,
            fg=TEXT_MUTED,
            font=(FONT_FAMILY, 13, "bold"),
        )
        self.preview_label.place(relx=0.5, rely=0.5, anchor="center", width=PREVIEW_WIDTH - 2, height=PREVIEW_HEIGHT - 2)

        log_outer, log_frame = self._make_card(
            right_panel,
            bg=SECTION_BG,
            border_color=SECTION_BORDER,
            padx=18,
            pady=18,
        )
        log_outer.grid(row=3, column=0, sticky="nsew", pady=(16, 0))
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(1, weight=1)

        tk.Label(
            log_frame,
            text="Activity Log",
            bg=SECTION_BG,
            fg=TEXT_PRIMARY,
            font=SECTION_FONT,
        ).grid(row=0, column=0, sticky="w")

        self.log_text = tk.Text(
            log_frame,
            height=14,
            wrap="word",
            state="disabled",
            bg=LOG_BG,
            fg=LOG_FG,
            insertbackground=LOG_FG,
            relief="flat",
            bd=0,
            padx=14,
            pady=14,
            highlightthickness=0,
            font=("Menlo", 11),
        )
        self.log_text.grid(row=1, column=0, sticky="nsew", pady=(12, 0))

        log_scrollbar = ThemedScrollbar(
            log_frame,
            command=self.log_text.yview,
            track_color=SCROLLBAR_TROUGH,
            thumb_color=SCROLLBAR_BG,
            active_thumb_color=SCROLLBAR_ACTIVE,
            width=12,
        )
        log_scrollbar.grid(row=1, column=1, sticky="ns", pady=(12, 0))
        self.log_text.configure(yscrollcommand=log_scrollbar.set)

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
        self.status_var.set("YouTube link pasted from clipboard. Starting Run Create...")
        self.log("Pasted YouTube link from clipboard.")
        self.log("Automatically starting Run Create after paste.")
        self.run_create()

    def copy_youtube_link(self) -> None:
        current_link = self.link_var.get().strip()
        if not current_link:
            messagebox.showwarning("Link Empty", "There is no YouTube link to copy.")
            return

        self.root.clipboard_clear()
        self.root.clipboard_append(current_link)
        self.root.update_idletasks()
        self.status_var.set("YouTube link copied to clipboard.")
        self.log("Copied YouTube link to clipboard.")

    def copy_mv_music_link(self, link: str) -> None:
        self.root.clipboard_clear()
        self.root.clipboard_append(link)
        self.root.update_idletasks()
        self.status_var.set("MV Music link copied to clipboard.")
        self.log(f"Copied MV Music link: {link}")

    def open_mv_music_link(self, link: str) -> None:
        try:
            webbrowser.open_new_tab(link)
            self.status_var.set("Opened MV Music link in browser.")
            self.log(f"Opened MV Music link: {link}")
        except Exception as exc:
            messagebox.showerror("Cannot Open Link", str(exc))
            self.log(f"Error opening MV Music link: {exc}")

    def get_mv_music_link(self, link: str) -> None:
        normalized_link = normalize_youtube_url(link)
        self.mark_mv_music_link_as_gotten(normalized_link)
        self.current_mv_music_items = [
            item
            for item in self.current_mv_music_items
            if normalize_youtube_url(item.get("url", "")) != normalized_link
        ]
        self.render_mv_music_list(self.current_mv_music_items)
        self.link_var.set(normalized_link)
        self.status_var.set("MV Music link selected. Starting Run Create...")
        self.log(f"Selected MV Music link: {normalized_link}")
        self.log("Automatically starting Run Create from MV Music list.")
        self.run_create()

    def list_mv_music(self) -> None:
        self.show_mv_music_window()
        self.render_mv_music_loading()

        def task() -> None:
            self.post_log("Loading random MV Music list...")
            try:
                items = self.fetch_random_music_videos()
                self.message_queue.put(("mv_list", items))
                self.post_status("Random MV Music list loaded.")
                self.post_log(f"Loaded {len(items)} random MV Music links.")
            except Exception as exc:
                self.post_error(str(exc))

        self.run_in_thread(task, busy_text="Loading random MV Music list...")

    def fetch_random_music_videos(self) -> list[dict[str, str]]:
        self.gotten_mv_links = self.load_gotten_mv_links()

        if yt_dlp is None:
            return self.build_fallback_mv_music()

        query = random.choice(MV_SEARCH_QUERIES)
        options = {
            "quiet": True,
            "skip_download": True,
            "no_warnings": True,
            "nocheckcertificate": True,
            "extract_flat": True,
            "default_search": "ytsearch",
        }
        try:
            with yt_dlp.YoutubeDL(options) as ydl:
                info = ydl.extract_info(f"ytsearch{MV_MUSIC_LIMIT * 5}:{query}", download=False)
        except Exception as exc:
            self.post_log(
                "Could not load random songs from YouTube search, so a built-in YouTube MV list was used. "
                f"Details: {strip_ansi_codes(str(exc))}"
            )
            return self.build_fallback_mv_music()

        entries = list(info.get("entries") or [])
        random.shuffle(entries)

        items: list[dict[str, str]] = []
        seen_urls: set[str] = set()
        for entry in entries:
            title = (entry.get("title") or "YouTube Music Video").strip()
            video_id = entry.get("id")
            raw_url = entry.get("url") or entry.get("webpage_url")
            if video_id:
                url = normalize_youtube_url(build_canonical_youtube_url(video_id))
            elif raw_url and str(raw_url).startswith("http"):
                url = normalize_youtube_url(str(raw_url))
            else:
                continue

            if url in seen_urls or url in self.gotten_mv_links:
                continue

            seen_urls.add(url)
            items.append({"title": title, "url": url})
            if len(items) >= MV_MUSIC_LIMIT:
                break

        if items:
            return items
        return self.build_fallback_mv_music()

    def build_fallback_mv_music(self) -> list[dict[str, str]]:
        self.gotten_mv_links = self.load_gotten_mv_links()
        available_items = [
            (title, normalize_youtube_url(url))
            for title, url in FALLBACK_MV_MUSIC
            if normalize_youtube_url(url) not in self.gotten_mv_links
        ]
        fallback_items = random.sample(available_items, k=min(MV_MUSIC_LIMIT, len(available_items)))
        return [{"title": title, "url": url} for title, url in fallback_items]

    def show_mv_music_window(self) -> None:
        if self.mv_music_window is not None and self.mv_music_window.winfo_exists():
            self.mv_music_window.deiconify()
            self.mv_music_window.lift()
            self.mv_music_window.focus_force()
            return

        window = tk.Toplevel(self.root)
        window.title("Random MV Music")
        window.geometry("760x620")
        window.minsize(620, 420)
        window.configure(bg=APP_BG)
        window.columnconfigure(0, weight=1)
        window.rowconfigure(1, weight=1)
        self.mv_music_window = window

        def handle_close() -> None:
            self.mv_music_window = None
            self.mv_music_body = None
            self.mv_music_canvas = None
            window.destroy()

        window.protocol("WM_DELETE_WINDOW", handle_close)

        header = tk.Frame(window, bg=APP_BG, padx=20, pady=18)
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)

        tk.Label(
            header,
            text="Random MV Music",
            bg=APP_BG,
            fg=TEXT_PRIMARY,
            font=TITLE_FONT,
        ).grid(row=0, column=0, sticky="w")

        ttk.Button(
            header,
            text="Refresh List",
            style="Action.TButton",
            command=self.list_mv_music,
        ).grid(row=0, column=1, sticky="e")

        body_shell = tk.Frame(window, bg=PANEL_BG, padx=16, pady=16)
        body_shell.grid(row=1, column=0, sticky="nsew", padx=20, pady=(0, 20))
        body_shell.columnconfigure(0, weight=1)
        body_shell.rowconfigure(0, weight=1)

        canvas = tk.Canvas(
            body_shell,
            bg=PANEL_BG,
            highlightthickness=0,
            bd=0,
        )
        canvas.grid(row=0, column=0, sticky="nsew")
        self.mv_music_canvas = canvas

        scrollbar = ThemedScrollbar(
            body_shell,
            command=canvas.yview,
            track_color=SCROLLBAR_TROUGH,
            thumb_color=SCROLLBAR_BG,
            active_thumb_color=SCROLLBAR_ACTIVE,
            width=12,
        )
        scrollbar.grid(row=0, column=1, sticky="ns", padx=(10, 0))
        canvas.configure(yscrollcommand=scrollbar.set)

        content = tk.Frame(canvas, bg=PANEL_BG)
        content.columnconfigure(0, weight=1)
        self.mv_music_body = content
        content_window = canvas.create_window((0, 0), window=content, anchor="nw")

        def update_scroll_region(_event=None) -> None:
            canvas.configure(scrollregion=canvas.bbox("all"))

        def update_content_width(event) -> None:
            canvas.itemconfigure(content_window, width=event.width)

        def scroll_with_mousewheel(event) -> None:
            if canvas.bbox("all"):
                canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        content.bind("<Configure>", update_scroll_region)
        canvas.bind("<Configure>", update_content_width)
        window.bind("<MouseWheel>", scroll_with_mousewheel)
        canvas.bind("<MouseWheel>", scroll_with_mousewheel)
        content.bind("<MouseWheel>", scroll_with_mousewheel)

    def render_mv_music_loading(self) -> None:
        if self.mv_music_body is None:
            return

        for child in self.mv_music_body.winfo_children():
            child.destroy()

        tk.Label(
            self.mv_music_body,
            text="Loading random YouTube songs...",
            bg=PANEL_BG,
            fg=TEXT_MUTED,
            font=BODY_FONT,
            pady=18,
        ).grid(row=0, column=0, sticky="w")

    def render_mv_music_list(self, items: list[dict[str, str]]) -> None:
        if self.mv_music_window is None or not self.mv_music_window.winfo_exists():
            return

        if self.mv_music_body is None:
            return

        self.current_mv_music_items = items

        for child in self.mv_music_body.winfo_children():
            child.destroy()

        if not items:
            tk.Label(
                self.mv_music_body,
                text="No unused MV Music links found. Click Refresh List to try another YouTube search.",
                bg=PANEL_BG,
                fg=TEXT_MUTED,
                font=BODY_FONT,
                wraplength=620,
                justify="left",
                pady=18,
            ).grid(row=0, column=0, sticky="w")
            return

        for row_index, item in enumerate(items):
            row = tk.Frame(
                self.mv_music_body,
                bg=PANEL_SOFT_BG,
                highlightbackground=RIGHT_PANEL_BORDER,
                highlightthickness=1,
                bd=0,
            )
            row.grid(row=row_index, column=0, sticky="ew", pady=(0, 8))
            row.columnconfigure(0, weight=1)

            text_frame = tk.Frame(row, bg=PANEL_SOFT_BG, padx=10, pady=8)
            text_frame.grid(row=0, column=0, sticky="ew")
            text_frame.columnconfigure(0, weight=1)

            title = item.get("title", "YouTube Music Video")
            url = item.get("url", "")

            tk.Label(
                text_frame,
                text=title,
                bg=PANEL_SOFT_BG,
                fg=TEXT_PRIMARY,
                font=(FONT_FAMILY, 10, "bold"),
                anchor="w",
                justify="left",
                wraplength=430,
            ).grid(row=0, column=0, sticky="ew")

            tk.Label(
                text_frame,
                text=url,
                bg=PANEL_SOFT_BG,
                fg=TEXT_MUTED,
                font=(FONT_FAMILY, 9),
                anchor="w",
                justify="left",
                wraplength=430,
            ).grid(row=1, column=0, sticky="ew", pady=(3, 0))

            ttk.Button(
                row,
                text="Copy",
                style="Action.TButton",
                command=lambda link=url: self.copy_mv_music_link(link),
            ).grid(row=0, column=1, sticky="ns", padx=(8, 0), pady=10)

            ttk.Button(
                row,
                text="Open",
                style="Action.TButton",
                command=lambda link=url: self.open_mv_music_link(link),
            ).grid(row=0, column=2, sticky="ns", padx=(8, 0), pady=10)

            ttk.Button(
                row,
                text="Get",
                style="Accent.TButton",
                command=lambda link=url: self.get_mv_music_link(link),
            ).grid(row=0, column=3, sticky="ns", padx=(8, 10), pady=10)

        if self.mv_music_canvas is not None:
            self.mv_music_canvas.yview_moveto(0)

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

        if self.is_protected_path(output_path):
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

    def is_protected_path(self, output_path: Path) -> bool:
        protected_paths = {
            Path("/").resolve(),
            Path.home().resolve(),
            Path.cwd().resolve(),
        }
        return output_path in protected_paths

    def prepare_output_dir_for_run(self, output_dir: str) -> Path:
        output_path = Path(output_dir).expanduser().resolve()

        if self.auto_delete_output.get():
            if self.is_protected_path(output_path):
                raise RuntimeError(
                    f"Automatic deletion is blocked for protected folder:\n\n{output_path}"
                )

            if output_path.exists():
                if not output_path.is_dir():
                    raise RuntimeError(f"The current output path is not a folder:\n\n{output_path}")

                shutil.rmtree(output_path)
                self.post_log(f"Automatically deleted output folder: {output_path}")
            else:
                self.post_log("Output folder did not exist, so nothing needed to be deleted.")

        output_path.mkdir(parents=True, exist_ok=True)
        return output_path

    def validate_inputs(self, *, create_output_dir: bool = True) -> tuple[str, str, str]:
        raw_url = self.link_var.get().strip()
        if not raw_url:
            raise ValueError("Please enter a YouTube link.")

        video_id = extract_video_id(raw_url)
        if not video_id:
            raise ValueError("Could not read the video ID from the YouTube link.")

        url = build_canonical_youtube_url(video_id)
        if raw_url != url:
            self.link_var.set(url)
            self.log(f"Normalized YouTube link: {url}")

        output_path = Path(self.output_dir.get()).expanduser()
        if create_output_dir:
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
        self.message_queue.put(("error", format_download_error(message)))

    def _poll_queue(self) -> None:
        while not self.message_queue.empty():
            kind, message = self.message_queue.get()
            if kind == "preview":
                self.handle_preview_message(message)
            elif kind == "mv_list":
                self.render_mv_music_list(message)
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

    def fetch_thumbnail_bytes(self, video_id: str) -> bytes:
        thumbnail_url = build_thumbnail_url(video_id)
        try:
            return fetch_url_bytes(thumbnail_url)
        except urllib.error.HTTPError:
            fallback_url = f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
            return fetch_url_bytes(fallback_url)

    def build_preview_image(self, raw: bytes):
        if Image is None or ImageTk is None:
            raise RuntimeError("Pillow is missing. Install it with: pip install pillow")

        image = Image.open(io.BytesIO(raw)).convert("RGB")
        resample = Image.Resampling.LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS
        image.thumbnail((PREVIEW_WIDTH, PREVIEW_HEIGHT), resample)

        canvas = Image.new("RGB", (PREVIEW_WIDTH, PREVIEW_HEIGHT), color=PANEL_SOFT_BG)
        offset_x = (PREVIEW_WIDTH - image.width) // 2
        offset_y = (PREVIEW_HEIGHT - image.height) // 2
        canvas.paste(image, (offset_x, offset_y))
        return ImageTk.PhotoImage(canvas)

    def fetch_thumbnail_image(self, video_id: str):
        raw = self.fetch_thumbnail_bytes(video_id)
        return self.build_preview_image(raw)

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
        raw = self.fetch_thumbnail_bytes(video_id)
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
                "`ffmpeg` was not found.\n\n"
                "Install it with Homebrew to convert to MP3:\n"
                "brew install ffmpeg\n\n"
                "Then close and reopen the application.",
            )
            self.log("Cannot download MP3 because ffmpeg is not installed or could not be found.")
            return False

        return True

    def download_mp3(self) -> None:
        if not self.download_mp3_enabled.get():
            self.status_var.set("MP3 download is disabled.")
            self.log("Download MP3 is unchecked, so no MP3 file was downloaded.")
            return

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
            url, video_id, output_dir = self.validate_inputs(create_output_dir=False)
        except ValueError as exc:
            messagebox.showwarning("Missing Information", str(exc))
            return

        should_download_mp3 = self.download_mp3_enabled.get()
        if should_download_mp3 and not self.ensure_mp3_dependencies():
            return

        def task() -> None:
            self.post_log(f"Starting full create flow for: {url}")
            try:
                output_path = self.prepare_output_dir_for_run(output_dir)
                filename = self.resolve_video_title(url, video_id)
                raw_thumbnail = self.fetch_thumbnail_bytes(video_id)
                self.post_log("Loading thumbnail preview...")
                preview_image = self.build_preview_image(raw_thumbnail)
                self.message_queue.put(("preview", preview_image))
                self.post_log("Thumbnail preview updated.")
                destination = output_path / f"{sanitize_filename(filename)}.jpg"
                destination.write_bytes(raw_thumbnail)
                self.post_log(f"Saved image: {destination}")
                if should_download_mp3:
                    self.post_log("Thumbnail download completed. Starting MP3 conversion...")
                    self.convert_youtube_to_mp3(url, str(output_path))
                    self.post_log(f"Completed MP3 for video ID: {video_id}")
                else:
                    self.post_log("Download MP3 is unchecked, so MP3 conversion was skipped.")
                self.post_status("Run Create completed successfully.")
            except Exception as exc:
                self.post_error(str(exc))

        self.run_in_thread(task, busy_text="Running full create flow...")

    def convert_youtube_to_mp3(self, url: str, output_dir: str) -> None:
        ffmpeg_path = shutil.which("ffmpeg")
        options = {
            "format": "bestaudio/best",
            "outtmpl": str(Path(output_dir) / "%(title)s.%(ext)s"),
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "nocheckcertificate": True,
            "retries": 10,
            "fragment_retries": 10,
            "extractor_retries": 5,
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }
            ],
        }

        if ffmpeg_path:
            options["ffmpeg_location"] = str(Path(ffmpeg_path).parent)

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
