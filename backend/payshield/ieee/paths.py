"""Where every real-data file lives (relative to backend/). Tests point ROOT at a temp folder."""
from __future__ import annotations

from pathlib import Path


class IEEEPaths:
    def __init__(self, root: Path | str = "."):
        root = Path(root)
        self.raw = root / "data" / "raw" / "ieee-cis"              # the Kaggle CSVs (never committed)
        self.processed = root / "data" / "processed" / "ieee-cis"  # parquet made by `prepare`
        self.artifacts = root / "artifacts" / "ieee"               # models, scores (not committed)
        self.reports = root / "reports" / "ieee"                   # small JSON results (committed)

    def split(self, name: str) -> Path:
        return self.processed / f"{name}.parquet"

    def report(self, name: str) -> Path:
        return self.reports / f"{name}.json"

    def ensure(self) -> "IEEEPaths":
        for p in (self.processed, self.artifacts, self.reports):
            p.mkdir(parents=True, exist_ok=True)
        return self


PATHS = IEEEPaths()
