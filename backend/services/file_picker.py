"""Native Windows local file picker dialog (zero-copy direct disk path selection)."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Optional

from ..config import ALLOWED_MEDIA_EXTENSIONS

_PICKER_LOCK = threading.Lock()


class FilePickerError(RuntimeError):
    """Raised when the native file picker cannot be opened."""


def pick_local_media_file() -> Optional[dict[str, object]]:
    """Open a native file dialog and return {path, name, size} or None if cancelled."""
    with _PICKER_LOCK:
        try:
            import tkinter as tk
            from tkinter import filedialog
        except Exception as exc:
            raise FilePickerError(
                "Native file picker (tkinter) is unavailable on this Python installation. "
                "Use drag-and-drop instead."
            ) from exc

        exts_pattern = " ".join(f"*{ext}" for ext in sorted(ALLOWED_MEDIA_EXTENSIONS))
        root = tk.Tk()
        try:
            root.withdraw()
            root.attributes("-topmost", True)
            root.update()
            selected = filedialog.askopenfilename(
                parent=root,
                title="Select Video or Audio File — TubeForge Studio",
                filetypes=[
                    ("Media Files", exts_pattern),
                    ("Video Files", "*.mp4 *.mkv *.mov *.webm *.avi *.m4v *.flv *.ts"),
                    ("Audio Files", "*.mp3 *.wav *.m4a *.flac *.ogg *.opus *.aac *.wma"),
                    ("All Files", "*.*"),
                ],
            )
        finally:
            try:
                root.destroy()
            except Exception:
                pass

        if not selected:
            return None

        file_path = Path(selected)
        if not file_path.is_file():
            raise FilePickerError("Selected file does not exist.")

        return {
            "path": str(file_path.resolve()),
            "name": file_path.name,
            "size": file_path.stat().st_size,
        }
