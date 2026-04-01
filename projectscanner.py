"""
Prompt Context Builder v2.0
Enhanced project scanner with deep scanning, metadata, checkbox ignore lists, and improved UX.
"""

import os
import sys
import time
import hashlib
import mimetypes
import threading
import tkinter as tk
from tkinter import filedialog, ttk, messagebox, font as tkfont
from pathlib import Path
from datetime import datetime
from collections import defaultdict

# ─────────────────────────────────────────────
#  TECH STACKS CONFIGURATION
# ─────────────────────────────────────────────

TECH_STACKS = {
    "🌐 General (Full)": {
        "description": "Any project — captures all text-based files",
        "exclude_dirs": {".git", ".svn", "__pycache__", "node_modules", "venv", ".venv",
                         "env", "dist", "build", ".idea", ".vscode", ".mypy_cache",
                         ".pytest_cache", "coverage", ".DS_Store"},
        "include_ext": {".py", ".js", ".jsx", ".ts", ".tsx", ".html", ".css", ".scss",
                        ".sass", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg",
                        ".md", ".rst", ".txt", ".env.example", ".sh", ".bash",
                        ".dockerfile", ".sql", ".graphql", ".proto"},
        "core_files": set(),
        "color": "#4A90D9",
    },
    "🐍 Django / Python": {
        "description": "Django, FastAPI, Flask — Python web frameworks",
        "exclude_dirs": {".git", "__pycache__", "venv", ".venv", "env", "static",
                         "media", "staticfiles", "migrations", ".mypy_cache",
                         ".pytest_cache", "htmlcov"},
        "include_ext": {".py", ".html", ".css", ".js", ".sh", ".yml", ".yaml",
                        ".toml", ".cfg", ".ini", ".txt", ".md", ".sql", ".env.example"},
        "core_files": {"manage.py", "requirements.txt", "requirements-dev.txt",
                       "settings.py", "urls.py", "wsgi.py", "asgi.py",
                       "pyproject.toml", "setup.py", "Dockerfile", "docker-compose.yml"},
        "color": "#3776AB",
    },
    "⚛️ React / Node.js": {
        "description": "React, Next.js, Vue, Vite — JS/TS frontends",
        "exclude_dirs": {".git", "node_modules", "dist", "build", "coverage",
                         ".next", ".nuxt", "out", ".turbo"},
        "include_ext": {".js", ".jsx", ".ts", ".tsx", ".css", ".scss", ".sass",
                        ".html", ".json", ".svg", ".md", ".env.example",
                        ".graphql", ".prisma"},
        "core_files": {"package.json", "package-lock.json", "yarn.lock", "pnpm-lock.yaml",
                       "vite.config.ts", "vite.config.js", "next.config.js", "next.config.ts",
                       "tailwind.config.js", "tailwind.config.ts", "tsconfig.json",
                       "index.html", ".eslintrc.js", ".eslintrc.json", "Dockerfile"},
        "color": "#61DAFB",
    },
    "🦀 Rust": {
        "description": "Rust projects with Cargo",
        "exclude_dirs": {".git", "target", ".cargo"},
        "include_ext": {".rs", ".toml", ".lock", ".md", ".sh", ".yaml", ".yml"},
        "core_files": {"Cargo.toml", "Cargo.lock", "build.rs", "Makefile"},
        "color": "#CE422B",
    },
    "🐹 Go": {
        "description": "Go modules and services",
        "exclude_dirs": {".git", "vendor", "bin", "dist"},
        "include_ext": {".go", ".mod", ".sum", ".yaml", ".yml", ".json", ".md",
                        ".sh", ".sql", ".proto"},
        "core_files": {"go.mod", "go.sum", "main.go", "Makefile", "Dockerfile"},
        "color": "#00ADD8",
    },
    "☕ Java / Spring": {
        "description": "Java, Spring Boot, Maven / Gradle",
        "exclude_dirs": {".git", "target", "build", ".gradle", ".idea",
                         "__MACOSX", ".settings"},
        "include_ext": {".java", ".xml", ".properties", ".yaml", ".yml",
                        ".gradle", ".md", ".sql", ".json"},
        "core_files": {"pom.xml", "build.gradle", "settings.gradle",
                       "application.properties", "application.yml", "Dockerfile"},
        "color": "#ED8B00",
    },
    "📱 Flutter / Dart": {
        "description": "Flutter mobile and web apps",
        "exclude_dirs": {".git", "build", ".dart_tool", ".pub-cache", ".flutter-plugins"},
        "include_ext": {".dart", ".yaml", ".yml", ".json", ".md", ".arb"},
        "core_files": {"pubspec.yaml", "pubspec.lock", "analysis_options.yaml"},
        "color": "#02569B",
    },
    "🔧 Custom": {
        "description": "Manually configure everything",
        "exclude_dirs": {".git"},
        "include_ext": set(),
        "core_files": set(),
        "color": "#8B5CF6",
    },
}

# Common ignore candidates shown in checkbox list
COMMON_IGNORE_DIRS = [
    ".git", ".svn", ".hg", "node_modules", "__pycache__", "venv", ".venv",
    "env", ".env", "dist", "build", "out", ".next", ".nuxt", "target",
    "vendor", ".gradle", ".idea", ".vscode", "coverage", "htmlcov",
    "staticfiles", "media", "static", "migrations", ".mypy_cache",
    ".pytest_cache", ".turbo", ".cargo", ".dart_tool", ".pub-cache",
    "logs", "tmp", "temp", ".DS_Store", "__MACOSX",
]

COMMON_IGNORE_EXTS = [
    ".pyc", ".pyo", ".pyd", ".class", ".jar", ".war",
    ".exe", ".dll", ".so", ".dylib", ".o", ".a",
    ".png", ".jpg", ".jpeg", ".gif", ".ico", ".svg", ".webp", ".bmp",
    ".mp3", ".mp4", ".wav", ".avi", ".mov",
    ".zip", ".tar", ".gz", ".rar", ".7z",
    ".pdf", ".docx", ".xlsx", ".pptx",
    ".lock", ".log", ".map",
]

# ─────────────────────────────────────────────
#  SCANNER ENGINE
# ─────────────────────────────────────────────

class ScanStats:
    def __init__(self):
        self.total_files = 0
        self.included_files = 0
        self.skipped_files = 0
        self.total_size = 0
        self.included_size = 0
        self.by_extension = defaultdict(int)
        self.largest_files = []
        self.errors = []


class ProjectScanner:
    MAX_FILE_SIZE = 1024 * 1024  # 1 MB default
    BINARY_CHECK_BYTES = 8192

    def __init__(self, exclude_dirs, include_ext, core_files,
                 max_depth=None, max_file_size_kb=500,
                 include_metadata=True, include_tree=True,
                 mode="Detailed", log_callback=None):
        self.exclude_dirs = set(exclude_dirs)
        self.include_ext = set(e.lower() for e in include_ext)
        self.core_files = set(core_files)
        self.max_depth = max_depth  # None = unlimited
        self.max_file_size = max_file_size_kb * 1024
        self.include_metadata = include_metadata
        self.include_tree = include_tree
        self.mode = mode
        self.log = log_callback or (lambda msg: None)
        self.stats = ScanStats()
        self._stop_flag = False

    def stop(self):
        self._stop_flag = True

    def is_binary(self, filepath):
        """Quick binary detection by reading first bytes."""
        try:
            with open(filepath, "rb") as f:
                chunk = f.read(self.BINARY_CHECK_BYTES)
            return b'\x00' in chunk
        except Exception:
            return True

    def should_exclude_dir(self, dirname):
        return dirname in self.exclude_dirs or dirname.startswith(".")

    def is_included_file(self, filename):
        if filename in self.core_files:
            return True
        ext = Path(filename).suffix.lower()
        return ext in self.include_ext

    def get_file_metadata(self, filepath):
        """Returns a dict of file metadata."""
        stat = os.stat(filepath)
        size = stat.st_size
        mtime = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
        ctime = datetime.fromtimestamp(stat.st_ctime).strftime("%Y-%m-%d %H:%M:%S")
        mime, _ = mimetypes.guess_type(filepath)

        # Fast checksum for smaller files
        checksum = "—"
        if size < 500 * 1024:
            try:
                with open(filepath, "rb") as f:
                    checksum = hashlib.md5(f.read()).hexdigest()[:12]
            except Exception:
                pass

        return {
            "size": size,
            "size_fmt": self._fmt_size(size),
            "modified": mtime,
            "created": ctime,
            "mime": mime or "text/plain",
            "checksum": checksum,
            "lines": None,  # filled after read
        }

    @staticmethod
    def _fmt_size(b):
        for unit in ("B", "KB", "MB", "GB"):
            if b < 1024:
                return f"{b:.1f} {unit}"
            b /= 1024
        return f"{b:.1f} TB"

    def read_file_safe(self, filepath):
        """Read file with encoding fallback. Returns (content, line_count, error)."""
        size = os.path.getsize(filepath)
        if size > self.max_file_size:
            return None, 0, f"File too large ({self._fmt_size(size)}, limit {self._fmt_size(self.max_file_size)})"

        if self.is_binary(filepath):
            return None, 0, "Binary file — skipped"

        for encoding in ("utf-8", "utf-8-sig", "windows-1251", "latin-1"):
            try:
                with open(filepath, "r", encoding=encoding, errors="strict") as f:
                    content = f.read()
                lines = content.count("\n") + 1
                return content, lines, None
            except (UnicodeDecodeError, PermissionError):
                continue
        return None, 0, "Unreadable encoding"

    def build_tree(self, root_path, prefix="", depth=0):
        """Build ASCII directory tree, respecting max_depth."""
        if self._stop_flag:
            return ""
        if self.max_depth is not None and depth >= self.max_depth:
            return prefix + "│   [depth limit reached]\n"

        result = []
        try:
            items = sorted(os.listdir(root_path))
        except PermissionError:
            return prefix + "  [Access Denied]\n"

        dirs = [i for i in items if os.path.isdir(os.path.join(root_path, i))
                and not self.should_exclude_dir(i)]
        files = [i for i in items if os.path.isfile(os.path.join(root_path, i))]
        visible = dirs + files

        for idx, name in enumerate(visible):
            path = os.path.join(root_path, name)
            is_last = idx == len(visible) - 1
            connector = "└── " if is_last else "├── "
            ext_prefix = "    " if is_last else "│   "

            if os.path.isdir(path):
                result.append(f"{prefix}{connector}📁 {name}/\n")
                result.append(self.build_tree(path, prefix + ext_prefix, depth + 1))
            else:
                size = ""
                try:
                    sz = os.path.getsize(path)
                    size = f"  [{self._fmt_size(sz)}]"
                except Exception:
                    pass
                result.append(f"{prefix}{connector}{name}{size}\n")

        return "".join(result)

    def collect(self, root_dir):
        """Main collection method. Returns full context string."""
        self._stop_flag = False
        self.stats = ScanStats()
        root_dir = str(Path(root_dir).resolve())
        project_name = os.path.basename(root_dir)

        lines = []

        # ── Header ──────────────────────────────
        lines.append("╔" + "═" * 78 + "╗")
        lines.append(f"║  PROJECT CONTEXT REPORT — {project_name:<50}║")
        lines.append(f"║  Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S'):<65}║")
        lines.append(f"║  Root: {root_dir:<71}║")
        lines.append("╚" + "═" * 78 + "╝\n")

        # ── Directory Tree ───────────────────────
        if self.include_tree:
            lines.append("┌─ DIRECTORY STRUCTURE " + "─" * 57 + "┐")
            lines.append(self.build_tree(root_dir))
            lines.append("└" + "─" * 79 + "┘\n")

        if self.mode == "Structure Only":
            self._append_summary(lines, root_dir)
            return "\n".join(lines)

        # ── File Collection ──────────────────────
        lines.append("┌─ FILE CONTENTS " + "─" * 63 + "┐\n")

        for root, dirs, files in os.walk(root_dir):
            if self._stop_flag:
                lines.append("\n[SCAN ABORTED BY USER]")
                break

            # Calculate current depth
            rel = os.path.relpath(root, root_dir)
            depth = 0 if rel == "." else rel.count(os.sep) + 1

            if self.max_depth is not None and depth >= self.max_depth:
                dirs.clear()
                continue

            # Filter excluded dirs in-place
            dirs[:] = sorted([
                d for d in dirs if not self.should_exclude_dir(d)
            ])

            for filename in sorted(files):
                if self._stop_flag:
                    break

                filepath = os.path.join(root, filename)
                rel_path = os.path.relpath(filepath, root_dir)
                self.stats.total_files += 1

                is_core = filename in self.core_files
                should_include = False

                if self.mode == "Detailed":
                    should_include = self.is_included_file(filename)
                elif self.mode == "Core Only":
                    should_include = is_core

                if not should_include:
                    self.stats.skipped_files += 1
                    continue

                self.log(f"  Reading: {rel_path}")
                content, line_count, error = self.read_file_safe(filepath)

                # Collect metadata
                try:
                    meta = self.get_file_metadata(filepath)
                except Exception as e:
                    meta = {"size_fmt": "?", "modified": "?", "created": "?",
                            "mime": "?", "checksum": "?", "size": 0}
                    error = error or str(e)

                ext = Path(filename).suffix.lower() or "(no ext)"
                self.stats.by_extension[ext] += 1

                if content is not None:
                    self.stats.included_files += 1
                    self.stats.included_size += meta.get("size", 0)
                    meta["lines"] = line_count

                    # ── File header ──
                    lines.append(f"\n{'─' * 80}")
                    flag = "★ CORE" if is_core else ""
                    lines.append(f"FILE: {rel_path}  {flag}")
                    lines.append("─" * 80)

                    if self.include_metadata:
                        lines.append(
                            f"  Size: {meta['size_fmt']}  |  "
                            f"Lines: {line_count}  |  "
                            f"Modified: {meta['modified']}  |  "
                            f"MD5: {meta['checksum']}"
                        )
                        lines.append(f"  MIME: {meta['mime']}")
                        lines.append("")

                    lines.append(content.rstrip())
                    lines.append("")

                else:
                    self.stats.skipped_files += 1
                    self.stats.errors.append((rel_path, error))
                    lines.append(f"\n{'─' * 80}")
                    lines.append(f"FILE: {rel_path}  [SKIPPED: {error}]")
                    lines.append("─" * 80)

        lines.append("\n└" + "─" * 79 + "┘")
        self._append_summary(lines, root_dir)
        return "\n".join(lines)

    def _append_summary(self, lines, root_dir):
        lines.append("\n┌─ SCAN SUMMARY " + "─" * 64 + "┐")
        lines.append(f"  Root directory : {root_dir}")
        lines.append(f"  Total files    : {self.stats.total_files}")
        lines.append(f"  Included       : {self.stats.included_files}")
        lines.append(f"  Skipped        : {self.stats.skipped_files}")
        lines.append(f"  Included size  : {self._fmt_size(self.stats.included_size)}")
        lines.append(f"  Max depth      : {'unlimited' if self.max_depth is None else self.max_depth}")

        if self.stats.by_extension:
            lines.append("\n  Extension breakdown:")
            for ext, count in sorted(self.stats.by_extension.items(), key=lambda x: -x[1]):
                lines.append(f"    {ext:<20} {count} files")

        if self.stats.errors:
            lines.append(f"\n  Skipped/Errors ({len(self.stats.errors)}):")
            for path, reason in self.stats.errors[:20]:
                lines.append(f"    {path}  → {reason}")

        lines.append("└" + "─" * 79 + "┘")
        lines.append(f"\n### END OF CONTEXT — {datetime.now().isoformat()}")


# ─────────────────────────────────────────────
#  GUI APPLICATION
# ─────────────────────────────────────────────

DARK_BG    = "#0F1117"
PANEL_BG   = "#1A1D27"
CARD_BG    = "#21253A"
BORDER     = "#2E3350"
ACCENT     = "#5B6AF0"
ACCENT2    = "#A78BFA"
TEXT       = "#E8EAF6"
TEXT_DIM   = "#8B90B0"
TEXT_MUTED = "#4A4F70"
SUCCESS    = "#4ADE80"
WARNING    = "#FACC15"
ERROR_C    = "#F87171"
FONT_MONO  = "Courier New"


def apply_dark_style(root):
    style = ttk.Style(root)
    style.theme_use("clam")

    style.configure(".", background=DARK_BG, foreground=TEXT,
                    fieldbackground=CARD_BG, troughcolor=PANEL_BG,
                    selectbackground=ACCENT, selectforeground=TEXT,
                    font=("Segoe UI", 10))

    style.configure("TFrame", background=DARK_BG)
    style.configure("Card.TFrame", background=CARD_BG, relief="flat")
    style.configure("Panel.TFrame", background=PANEL_BG, relief="flat")

    style.configure("TLabel", background=DARK_BG, foreground=TEXT)
    style.configure("Dim.TLabel", background=DARK_BG, foreground=TEXT_DIM, font=("Segoe UI", 9))
    style.configure("Card.TLabel", background=CARD_BG, foreground=TEXT)
    style.configure("Heading.TLabel", background=DARK_BG, foreground=TEXT,
                    font=("Segoe UI", 11, "bold"))
    style.configure("Title.TLabel", background=DARK_BG, foreground=ACCENT2,
                    font=("Segoe UI", 18, "bold"))
    style.configure("Sub.TLabel", background=DARK_BG, foreground=TEXT_DIM,
                    font=("Segoe UI", 9))

    style.configure("TCombobox", fieldbackground=CARD_BG, background=CARD_BG,
                    foreground=TEXT, arrowcolor=ACCENT2, bordercolor=BORDER)
    style.map("TCombobox", fieldbackground=[("readonly", CARD_BG)])

    style.configure("TEntry", fieldbackground=CARD_BG, foreground=TEXT,
                    bordercolor=BORDER, insertcolor=TEXT)

    style.configure("TCheckbutton", background=DARK_BG, foreground=TEXT_DIM,
                    font=("Segoe UI", 9))
    style.map("TCheckbutton", background=[("active", DARK_BG)])

    style.configure("TRadiobutton", background=DARK_BG, foreground=TEXT_DIM,
                    font=("Segoe UI", 9))
    style.map("TRadiobutton", background=[("active", DARK_BG)])

    style.configure("TNotebook", background=PANEL_BG, bordercolor=BORDER, tabmargins=[2, 4, 0, 0])
    style.configure("TNotebook.Tab", background=CARD_BG, foreground=TEXT_DIM,
                    padding=[14, 6], font=("Segoe UI", 9))
    style.map("TNotebook.Tab",
              background=[("selected", PANEL_BG)],
              foreground=[("selected", ACCENT2)])

    style.configure("Run.TButton", background=ACCENT, foreground="#FFFFFF",
                    font=("Segoe UI", 11, "bold"), padding=[20, 10],
                    borderwidth=0, relief="flat")
    style.map("Run.TButton",
              background=[("active", ACCENT2), ("disabled", TEXT_MUTED)],
              foreground=[("disabled", TEXT_DIM)])

    style.configure("Action.TButton", background=CARD_BG, foreground=TEXT_DIM,
                    font=("Segoe UI", 9), padding=[10, 5], borderwidth=1, relief="flat")
    style.map("Action.TButton",
              background=[("active", BORDER)],
              foreground=[("active", TEXT)])

    style.configure("TScale", background=DARK_BG, troughcolor=CARD_BG,
                    sliderlength=18, sliderrelief="flat")
    style.configure("TProgressbar", background=ACCENT, troughcolor=CARD_BG,
                    bordercolor=BORDER, thickness=6)

    style.configure("Treeview", background=CARD_BG, foreground=TEXT_DIM,
                    fieldbackground=CARD_BG, bordercolor=BORDER,
                    rowheight=26, font=("Segoe UI", 9))
    style.configure("Treeview.Heading", background=PANEL_BG, foreground=TEXT_DIM,
                    bordercolor=BORDER, font=("Segoe UI", 9, "bold"))
    style.map("Treeview", background=[("selected", ACCENT)],
              foreground=[("selected", "#FFFFFF")])

    style.configure("TScrollbar", background=PANEL_BG, troughcolor=DARK_BG,
                    arrowcolor=TEXT_MUTED, bordercolor=DARK_BG, width=8)


class CheckboxList(ttk.Frame):
    """Scrollable list with checkboxes."""

    def __init__(self, parent, items, checked_by_default=True, columns=2, **kw):
        super().__init__(parent, style="Card.TFrame", **kw)
        self.vars = {}
        self._build(items, checked_by_default, columns)

    def _build(self, items, checked, columns):
        canvas = tk.Canvas(self, bg=CARD_BG, bd=0, highlightthickness=0, height=180)
        scroll = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)

        inner = ttk.Frame(canvas, style="Card.TFrame")
        canvas_window = canvas.create_window((0, 0), window=inner, anchor="nw")

        def on_resize(e):
            canvas.itemconfig(canvas_window, width=e.width)

        def on_frame_configure(e):
            canvas.configure(scrollregion=canvas.bbox("all"))

        canvas.bind("<Configure>", on_resize)
        inner.bind("<Configure>", on_frame_configure)
        canvas.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(int(-1*(e.delta/120)), "units"))

        for idx, item in enumerate(items):
            var = tk.BooleanVar(value=checked)
            self.vars[item] = var
            col = idx % columns
            row = idx // columns
            cb = ttk.Checkbutton(inner, text=item, variable=var, style="TCheckbutton")
            cb.grid(row=row, column=col, sticky="w", padx=6, pady=1)

        canvas.pack(side="left", fill="both", expand=True, padx=(4, 0), pady=4)
        scroll.pack(side="right", fill="y", pady=4)

    def get_checked(self):
        return {k for k, v in self.vars.items() if v.get()}

    def get_unchecked(self):
        return {k for k, v in self.vars.items() if not v.get()}

    def check_all(self):
        for v in self.vars.values():
            v.set(True)

    def uncheck_all(self):
        for v in self.vars.values():
            v.set(False)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Prompt Context Builder  v2.0")
        self.geometry("960x780")
        self.minsize(800, 640)
        self.configure(bg=DARK_BG)

        apply_dark_style(self)

        self._scanner = None
        self._scan_thread = None
        self._is_running = False

        self.selected_path  = tk.StringVar()
        self.selected_stack = tk.StringVar(value=list(TECH_STACKS.keys())[0])
        self.selected_mode  = tk.StringVar(value="Detailed")
        self.depth_var      = tk.IntVar(value=0)   # 0 = unlimited
        self.max_size_var   = tk.IntVar(value=500)  # KB
        self.include_meta   = tk.BooleanVar(value=True)
        self.include_tree   = tk.BooleanVar(value=True)
        self.open_after     = tk.BooleanVar(value=True)

        self._build_ui()
        self.update_stack_info()

    # ─── UI BUILD ───────────────────────────────

    def _build_ui(self):
        # Top bar
        top = ttk.Frame(self, style="TFrame")
        top.pack(fill="x", padx=20, pady=(16, 0))

        ttk.Label(top, text="⚡ Context Builder", style="Title.TLabel").pack(side="left")
        ttk.Label(top, text="  v2.0 — deep scanner for LLM prompts", style="Sub.TLabel").pack(side="left", pady=(6, 0))

        # Notebook tabs
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=16, pady=10)

        tab1 = ttk.Frame(self.nb, style="TFrame")
        tab2 = ttk.Frame(self.nb, style="TFrame")
        tab3 = ttk.Frame(self.nb, style="TFrame")

        self.nb.add(tab1, text="  📂  Project & Stack  ")
        self.nb.add(tab2, text="  🔧  Filters & Depth  ")
        self.nb.add(tab3, text="  📋  Console & Output  ")

        self._build_tab1(tab1)
        self._build_tab2(tab2)
        self._build_tab3(tab3)

        # Bottom action bar
        bot = ttk.Frame(self, style="Panel.TFrame")
        bot.pack(fill="x", padx=0, pady=0, side="bottom")

        self.progress = ttk.Progressbar(bot, mode="indeterminate", style="TProgressbar")
        self.progress.pack(fill="x", padx=0, pady=(0, 0))

        btn_row = ttk.Frame(bot, style="Panel.TFrame")
        btn_row.pack(fill="x", padx=20, pady=8)

        self.status_lbl = ttk.Label(btn_row, text="Ready.", style="Dim.TLabel")
        self.status_lbl.pack(side="left")

        self.btn_stop = ttk.Button(btn_row, text="■  Stop", style="Action.TButton",
                                    command=self.stop_scan, state="disabled")
        self.btn_stop.pack(side="right", padx=(6, 0))

        self.btn_run = ttk.Button(btn_row, text="▶  BUILD CONTEXT",
                                   style="Run.TButton", command=self.run_scan)
        self.btn_run.pack(side="right")

    # ── Tab 1: Project & Stack ───────────────

    def _build_tab1(self, parent):
        parent.columnconfigure(0, weight=1)

        # Project path
        s1 = self._section(parent, "1  Project Directory", row=0)
        s1.columnconfigure(0, weight=1)

        path_row = ttk.Frame(s1, style="Card.TFrame")
        path_row.grid(row=0, column=0, sticky="ew", padx=12, pady=(0, 10))
        path_row.columnconfigure(0, weight=1)

        self.path_entry = ttk.Entry(path_row, textvariable=self.selected_path,
                                     font=("Segoe UI", 10))
        self.path_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8), ipady=6)

        ttk.Button(path_row, text="Browse…", style="Action.TButton",
                   command=self.browse_dir).grid(row=0, column=1)

        # Stack selector
        s2 = self._section(parent, "2  Technology Stack", row=1)
        s2.columnconfigure(0, weight=1)

        stack_cb = ttk.Combobox(s2, textvariable=self.selected_stack,
                                 values=list(TECH_STACKS.keys()),
                                 state="readonly", font=("Segoe UI", 10))
        stack_cb.grid(row=0, column=0, sticky="ew", padx=12, pady=(0, 8), ipady=4)
        stack_cb.bind("<<ComboboxSelected>>", lambda e: self.update_stack_info())

        self.stack_desc = ttk.Label(s2, text="", style="Dim.TLabel", wraplength=700)
        self.stack_desc.grid(row=1, column=0, sticky="w", padx=14, pady=(0, 8))

        # Mode
        s3 = self._section(parent, "3  Scan Mode", row=2)

        modes = [
            ("Detailed — all matching files", "Detailed"),
            ("Core Only — key config / entry files", "Core Only"),
            ("Structure Only — directory tree, no file content", "Structure Only"),
        ]
        for i, (label, val) in enumerate(modes):
            ttk.Radiobutton(s3, text=label, variable=self.selected_mode,
                             value=val).grid(row=i, column=0, sticky="w",
                                             padx=14, pady=3)

        # Options
        s4 = self._section(parent, "4  Output Options", row=3)
        ttk.Checkbutton(s4, text="Include file metadata (size, modified date, MD5 checksum)",
                         variable=self.include_meta).grid(row=0, column=0, sticky="w", padx=14, pady=2)
        ttk.Checkbutton(s4, text="Include directory tree at top of output",
                         variable=self.include_tree).grid(row=1, column=0, sticky="w", padx=14, pady=2)
        ttk.Checkbutton(s4, text="Open output file in default editor after build",
                         variable=self.open_after).grid(row=2, column=0, sticky="w", padx=14, pady=2)

    # ── Tab 2: Filters ────────────────────────

    def _build_tab2(self, parent):
        parent.columnconfigure(0, weight=1)

        # Depth control
        s1 = self._section(parent, "Scan Depth", row=0)
        s1.columnconfigure(1, weight=1)

        ttk.Label(s1, text="Max directory depth:", style="Card.TLabel").grid(
            row=0, column=0, sticky="w", padx=14, pady=(4, 0))

        depth_inner = ttk.Frame(s1, style="Card.TFrame")
        depth_inner.grid(row=0, column=1, sticky="ew", padx=(4, 14))
        depth_inner.columnconfigure(0, weight=1)

        self.depth_label = ttk.Label(depth_inner, text="Unlimited",
                                      foreground=ACCENT2, background=CARD_BG,
                                      font=("Segoe UI", 10, "bold"), width=10)
        self.depth_label.grid(row=0, column=1, padx=10)

        scale = ttk.Scale(depth_inner, from_=0, to=15, orient="horizontal",
                           variable=self.depth_var, command=self._on_depth_change)
        scale.grid(row=0, column=0, sticky="ew")

        ttk.Label(s1, text="0 = unlimited depth. Increase to limit how deep the scanner descends.",
                   style="Dim.TLabel").grid(row=1, column=0, columnspan=2, sticky="w", padx=14, pady=(2, 8))

        # Max file size
        s1b = self._section(parent, "File Size Limit", row=1)
        s1b.columnconfigure(1, weight=1)

        ttk.Label(s1b, text="Max file size (KB):", style="Card.TLabel").grid(
            row=0, column=0, sticky="w", padx=14, pady=4)
        self.size_entry = ttk.Entry(s1b, textvariable=self.max_size_var, width=8,
                                     font=("Segoe UI", 10))
        self.size_entry.grid(row=0, column=1, sticky="w", padx=4, ipady=4)
        ttk.Label(s1b, text="Files larger than this will be skipped (content replaced with note).",
                   style="Dim.TLabel").grid(row=1, column=0, columnspan=2, sticky="w", padx=14, pady=(0, 8))

        # Ignore dirs
        s2 = self._section(parent, "Ignore Directories  (✓ = will be excluded)", row=2)
        s2.columnconfigure(0, weight=1)

        dir_btn_row = ttk.Frame(s2, style="Card.TFrame")
        dir_btn_row.grid(row=0, column=0, sticky="ew", padx=8, pady=(4, 2))

        ttk.Button(dir_btn_row, text="Check All", style="Action.TButton",
                    command=lambda: self.dir_checks.check_all()).pack(side="left", padx=4)
        ttk.Button(dir_btn_row, text="Uncheck All", style="Action.TButton",
                    command=lambda: self.dir_checks.uncheck_all()).pack(side="left", padx=4)

        self.dir_checks = CheckboxList(s2, sorted(COMMON_IGNORE_DIRS),
                                        checked_by_default=True, columns=4)
        self.dir_checks.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 8))

        # Extra ignore dirs
        ttk.Label(s2, text="Additional dirs to exclude (comma-separated):",
                   style="Dim.TLabel").grid(row=2, column=0, sticky="w", padx=14)
        self.extra_dirs = ttk.Entry(s2, font=("Segoe UI", 9))
        self.extra_dirs.grid(row=3, column=0, sticky="ew", padx=12, pady=(2, 8), ipady=4)

        # Ignore extensions
        s3 = self._section(parent, "Ignore File Extensions  (✓ = will be excluded)", row=3)
        s3.columnconfigure(0, weight=1)

        ext_btn_row = ttk.Frame(s3, style="Card.TFrame")
        ext_btn_row.grid(row=0, column=0, sticky="ew", padx=8, pady=(4, 2))

        ttk.Button(ext_btn_row, text="Check All", style="Action.TButton",
                    command=lambda: self.ext_checks.check_all()).pack(side="left", padx=4)
        ttk.Button(ext_btn_row, text="Uncheck All", style="Action.TButton",
                    command=lambda: self.ext_checks.uncheck_all()).pack(side="left", padx=4)

        self.ext_checks = CheckboxList(s3, sorted(COMMON_IGNORE_EXTS),
                                        checked_by_default=True, columns=4)
        self.ext_checks.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 8))

    # ── Tab 3: Console ────────────────────────

    def _build_tab3(self, parent):
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)

        hdr = ttk.Frame(parent, style="TFrame")
        hdr.grid(row=0, column=0, sticky="ew", padx=10, pady=(8, 4))

        ttk.Label(hdr, text="Scan Console", style="Heading.TLabel").pack(side="left")
        ttk.Button(hdr, text="Clear", style="Action.TButton",
                    command=self.clear_log).pack(side="right")
        ttk.Button(hdr, text="Open Output File", style="Action.TButton",
                    command=self._open_output).pack(side="right", padx=6)

        self.log_text = tk.Text(parent, font=(FONT_MONO, 9),
                                 bg=PANEL_BG, fg=TEXT_DIM,
                                 insertbackground=TEXT, selectbackground=ACCENT,
                                 bd=0, padx=10, pady=8, wrap="none",
                                 state="disabled")
        self.log_text.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 8))

        sb = ttk.Scrollbar(parent, orient="vertical", command=self.log_text.yview)
        sb.grid(row=1, column=1, sticky="ns", pady=(0, 8))
        self.log_text.configure(yscrollcommand=sb.set)

        # Tag colors
        self.log_text.tag_configure("info",    foreground=TEXT_DIM)
        self.log_text.tag_configure("success", foreground=SUCCESS)
        self.log_text.tag_configure("warn",    foreground=WARNING)
        self.log_text.tag_configure("error",   foreground=ERROR_C)
        self.log_text.tag_configure("accent",  foreground=ACCENT2)

        self._output_path = None

    # ─── Helpers ────────────────────────────────

    def _section(self, parent, title, row):
        lbl = ttk.Label(parent, text=f"  {title}", style="Heading.TLabel")
        lbl.grid(row=row * 2, column=0, sticky="w", padx=8, pady=(14, 2))

        frame = ttk.Frame(parent, style="Card.TFrame")
        frame.grid(row=row * 2 + 1, column=0, sticky="ew", padx=8, pady=(0, 4))
        frame.columnconfigure(0, weight=1)

        # Separator line at top of card
        sep = tk.Frame(frame, bg=ACCENT, height=2)
        sep.grid(row=99, column=0, columnspan=10, sticky="ew")

        return frame

    def update_stack_info(self):
        name = self.selected_stack.get()
        info = TECH_STACKS.get(name, {})
        desc = info.get("description", "")
        self.stack_desc.configure(text=f"ℹ  {desc}")

    def _on_depth_change(self, val):
        v = int(float(val))
        self.depth_var.set(v)
        self.depth_label.configure(text="Unlimited" if v == 0 else str(v))

    def browse_dir(self):
        path = filedialog.askdirectory(title="Select Project Root")
        if path:
            self.selected_path.set(path)
            self.log(f"Project path: {path}", "accent")

    def log(self, msg, tag="info"):
        self.log_text.config(state="normal")
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_text.insert("end", f"[{ts}] {msg}\n", tag)
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    def clear_log(self):
        self.log_text.config(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.config(state="disabled")

    def _open_output(self):
        if self._output_path and os.path.exists(self._output_path):
            os.startfile(self._output_path) if sys.platform == "win32" else \
                os.system(f'xdg-open "{self._output_path}"')
        else:
            messagebox.showinfo("No file", "No output file yet — run a scan first.")

    def set_status(self, msg):
        self.status_lbl.configure(text=msg)

    # ─── Scan Logic ─────────────────────────────

    def _build_scanner_config(self):
        stack_name = self.selected_stack.get()
        config = TECH_STACKS.get(stack_name, TECH_STACKS["🌐 General (Full)"])

        # Start with stack defaults
        exclude_dirs = set(config["exclude_dirs"])
        include_ext  = set(config["include_ext"])
        core_files   = set(config["core_files"])

        # Add checked common ignore dirs
        exclude_dirs |= self.dir_checks.get_checked()

        # Add extra dirs from text field
        extra_raw = self.extra_dirs.get().strip()
        if extra_raw:
            for d in extra_raw.split(","):
                d = d.strip()
                if d:
                    exclude_dirs.add(d)

        # For Custom stack — include everything not binary
        if stack_name == "🔧 Custom":
            include_ext = {"*"}  # handled specially

        # Remove checked ignore extensions from include_ext
        ignored_exts = self.ext_checks.get_checked()
        include_ext -= ignored_exts

        depth = self.depth_var.get()
        max_depth = None if depth == 0 else depth
        max_size_kb = self.max_size_var.get()

        return dict(
            exclude_dirs=exclude_dirs,
            include_ext=include_ext,
            core_files=core_files,
            max_depth=max_depth,
            max_file_size_kb=max_size_kb,
            include_metadata=self.include_meta.get(),
            include_tree=self.include_tree.get(),
            mode=self.selected_mode.get(),
            log_callback=lambda msg: self.after(0, self.log, msg, "info"),
        )

    def run_scan(self):
        root_dir = self.selected_path.get().strip()
        if not root_dir or not os.path.isdir(root_dir):
            messagebox.showerror("Error", "Please select a valid project directory first.")
            return

        if self._is_running:
            return

        self._is_running = True
        self.btn_run.config(state="disabled")
        self.btn_stop.config(state="normal")
        self.progress.start(12)
        self.nb.select(2)  # switch to console tab

        self.log("=" * 60, "accent")
        self.log(f"Starting scan of: {root_dir}", "accent")
        self.log(f"Stack: {self.selected_stack.get()}  |  Mode: {self.selected_mode.get()}", "accent")
        self.log("=" * 60, "accent")

        cfg = self._build_scanner_config()

        def worker():
            try:
                scanner = ProjectScanner(**cfg)
                self._scanner = scanner
                t0 = time.time()
                context = scanner.collect(root_dir)
                elapsed = time.time() - t0

                # Save
                safe_name = os.path.basename(root_dir).replace(" ", "_")
                ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                out_path = os.path.join(os.path.dirname(root_dir),
                                         f"{safe_name}_context_{ts}.txt")
                with open(out_path, "w", encoding="utf-8") as f:
                    f.write(context)

                self._output_path = out_path
                stats = scanner.stats

                self.after(0, self.log, "─" * 50, "accent")
                self.after(0, self.log,
                            f"✅ Done in {elapsed:.1f}s  |  "
                            f"{stats.included_files} files  |  "
                            f"{ProjectScanner._fmt_size(None, stats.included_size)}", "success")
                self.after(0, self.log, f"Output: {out_path}", "success")
                self.after(0, self.set_status,
                            f"✓ {stats.included_files} files — saved to {os.path.basename(out_path)}")

                if self.open_after.get() and not scanner._stop_flag:
                    self.after(500, self._open_output)

                self.after(0, lambda: messagebox.showinfo(
                    "Done ✅",
                    f"Context built successfully!\n\n"
                    f"Files included: {stats.included_files}\n"
                    f"Total size: {ProjectScanner._fmt_size(None, stats.included_size)}\n"
                    f"Time: {elapsed:.1f}s\n\n"
                    f"Saved to:\n{out_path}"
                ))

            except Exception as ex:
                import traceback
                err = traceback.format_exc()
                self.after(0, self.log, f"❌ Error: {ex}", "error")
                self.after(0, self.log, err, "error")
                self.after(0, self.set_status, f"Error: {ex}")

            finally:
                self.after(0, self._finish_scan)

        self._scan_thread = threading.Thread(target=worker, daemon=True)
        self._scan_thread.start()

    def stop_scan(self):
        if self._scanner:
            self._scanner.stop()
            self.log("⏹ Scan stop requested…", "warn")
            self.set_status("Stopping…")

    def _finish_scan(self):
        self._is_running = False
        self.btn_run.config(state="normal")
        self.btn_stop.config(state="disabled")
        self.progress.stop()


# ─────────────────────────────────────────────
#  ENTRY POINT
# ─────────────────────────────────────────────

if __name__ == "__main__":
    app = App()
    app.mainloop()