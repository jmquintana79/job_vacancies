"""Filesystem paths used across the project.

All paths are derived from the project root, so they work regardless of the
current working directory. The data root can be overridden with the
``JOB_VACANCIES_DATA_DIR`` environment variable (e.g. to keep data on another disk).
"""

import os
from pathlib import Path

# Project root: <root>/src/job_vacancies/config/paths.py -> parents[3] == <root>
ROOT_DIR: Path = Path(__file__).resolve().parents[3]

# Root folder for every dataset handled by the project
DATA_DIR: Path = Path(os.environ.get("JOB_VACANCIES_DATA_DIR", ROOT_DIR / "data"))

# Data exactly as downloaded from each source, one subfolder per source (never modified)
RAW_DIR: Path = DATA_DIR / "raw"

# Intermediate transformations (cleaned, deduplicated or merged data)
INTERIM_DIR: Path = DATA_DIR / "interim"

# Final tables ready for analysis and dashboards
PROCESSED_DIR: Path = DATA_DIR / "processed"

# Small reference tables kept in the repository and editable by hand (e.g. companies.csv)
REFERENCE_DIR: Path = ROOT_DIR / "reference"

# Generated HTML dashboards
DASHBOARDS_DIR: Path = ROOT_DIR / "dashboards"


def source_dir(source: str) -> Path:
    """Return the raw data folder of a source (not created).

    Args:
        source: Source name, e.g. ``"indeed"``.

    Returns:
        Path of the folder holding the raw downloads of that source.
    """
    return RAW_DIR / source


def ensure_data_dirs() -> None:
    """Create the data folders if they do not exist yet."""
    for path in (RAW_DIR, INTERIM_DIR, PROCESSED_DIR):
        path.mkdir(parents=True, exist_ok=True)
