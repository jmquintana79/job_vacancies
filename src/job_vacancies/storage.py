"""Saving and loading of the downloaded tables as parquet files."""

import logging
from datetime import date
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)


def save_table(df: pd.DataFrame, path: Path) -> Path:
    """Write a table to parquet, creating the parent folders.

    Args:
        df: Table to save.
        path: Destination ``.parquet`` file (overwritten if it exists).

    Returns:
        The path written.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    logger.info("Saved %d rows to %s", len(df), path)
    return path


def snapshot_path(folder: Path, day: date, name: str = "snapshot") -> Path:
    """Return the path of a daily snapshot, partitioned Hive-style by date.

    The ``date=YYYY-MM-DD`` folders let ``pd.read_parquet(folder)`` load every day at once
    with the date as a column.

    Args:
        folder: Root folder of the snapshots of one source.
        day: Day of the snapshot.
        name: File name without extension.

    Returns:
        Path ``<folder>/date=<day>/<name>.parquet`` (not created).
    """
    return folder / f"date={day.isoformat()}" / f"{name}.parquet"


def load_snapshots(folder: Path) -> pd.DataFrame:
    """Load every daily snapshot of a folder into one table.

    Args:
        folder: Root folder of the snapshots (see ``snapshot_path``).

    Returns:
        All snapshots concatenated, with a ``date`` column; empty if there are none.
    """
    files = sorted(folder.glob("date=*/*.parquet"))
    if not files:
        return pd.DataFrame()
    frames = []
    for file in files:
        df = pd.read_parquet(file)
        df["date"] = pd.Timestamp(file.parent.name.removeprefix("date="))
        frames.append(df)
    return pd.concat(frames, ignore_index=True)
