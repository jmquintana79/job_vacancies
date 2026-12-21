"""Companies that look for experts to train and evaluate AI models.

Their ads are mostly one-off, remote assignments rather than jobs, and they are many, so the lists
of ads tag them and can hide them. The companies are in ``reference/ai_training.csv``, with the
same name as in ``reference/companies.csv``: the tag depends on the company, not on each ad.
"""

from pathlib import Path

import pandas as pd

from job_vacancies.config import REFERENCE_DIR

AI_TRAINING_FILE = REFERENCE_DIR / "ai_training.csv"


def load(path: Path | None = None) -> set[str]:
    """Read the companies.

    Args:
        path: CSV with a ``company`` column (default: ``reference/ai_training.csv``).

    Returns:
        Their names, or an empty set if there is no file.
    """
    path = path or AI_TRAINING_FILE
    if not path.is_file():
        return set()
    names = pd.read_csv(path, dtype=str, keep_default_na=False)["company"].str.strip()
    return set(names[names != ""])


def add_flag(ads: pd.DataFrame, names: set[str] | None = None) -> pd.DataFrame:
    """Add the column ``ai_training``: whether the ad is from one of these companies.

    Args:
        ads: Ads with the canonical ``company`` (``companies.add_sector``).
        names: Companies (default: :func:`load`).
    """
    names = load() if names is None else names
    return ads.assign(ai_training=ads["company"].isin(names))
