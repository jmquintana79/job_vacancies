"""Project configuration: filesystem paths and other static settings."""

from job_vacancies.config import paths
from job_vacancies.config.paths import (
    DASHBOARDS_DIR,
    DATA_DIR,
    INTERIM_DIR,
    PROCESSED_DIR,
    RAW_DIR,
    REFERENCE_DIR,
    ROOT_DIR,
    ensure_data_dirs,
    source_dir,
)

__all__ = [
    "DASHBOARDS_DIR",
    "DATA_DIR",
    "INTERIM_DIR",
    "PROCESSED_DIR",
    "RAW_DIR",
    "REFERENCE_DIR",
    "ROOT_DIR",
    "ensure_data_dirs",
    "paths",
    "source_dir",
]
