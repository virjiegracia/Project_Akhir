"""Data yang dibutuhkan untuk menyusun laporan PDF & Excel."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class ReportData:
    description: str = ""
    mood_tags: dict = field(default_factory=dict)
    favorites: list[dict] = field(default_factory=list)
    results: list[dict] = field(default_factory=list)
    playlist: list[dict] = field(default_factory=list)
    summary: str = ""
    meta: dict = field(default_factory=dict)
    mode_label: str = "Demo"
    generated_at: datetime = field(default_factory=datetime.now)

    @property
    def file_stem(self) -> str:
        return f"TuneMatch_Laporan_{self.generated_at:%Y%m%d_%H%M}"
