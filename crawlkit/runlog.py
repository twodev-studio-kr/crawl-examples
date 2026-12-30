"""Print progress lines with a timestamp and keep them so a run can be saved as run.log."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path


class RunLog:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def __call__(self, message: str) -> None:
        self.lines.append(f"{datetime.now():%H:%M:%S} {message}")
        print(self.lines[-1], flush=True)

    def save(self, path: Path) -> None:
        path.write_text("\n".join(self.lines) + "\n", encoding="utf-8")
