"""Project settings and secrets read from the ``.credentials`` file at the project root.

``.credentials`` uses the ``.env`` syntax (``NAME=value`` lines) and is never versioned; the
template is ``.credentials.example``. Environment variables take precedence over the file.
"""

import os
from pathlib import Path

from dotenv import dotenv_values

from job_vacancies.config import ROOT_DIR

CREDENTIALS_FILE: Path = ROOT_DIR / ".credentials"


def get(verbose: bool = False) -> dict[str, str | None]:
    """Get every value of the ``.credentials`` file.

    Args:
        verbose: Print the file path and the variable names found (never the values).

    Returns:
        Dictionary with every variable of the file and its value; empty if there is no file.
    """
    config = dotenv_values(CREDENTIALS_FILE) if CREDENTIALS_FILE.is_file() else {}
    if verbose:
        print(f'[info] credentials path: "{CREDENTIALS_FILE}"')
        print(f"[info] variables: {', '.join(config)}")
    return config


def optional(name: str, default: str) -> str:
    """Return a setting, from the environment first, then ``.credentials``, then the default.

    Args:
        name: Variable name, e.g. ``"JOOBLE_HOST"``.
        default: Value used when the variable is missing or empty.

    Returns:
        The value of the variable.
    """
    return os.environ.get(name) or get().get(name) or default


def require(name: str) -> str:
    """Return a required setting, from the environment first and then from ``.credentials``.

    Args:
        name: Variable name, e.g. ``"JOOBLE_API_KEY"``.

    Returns:
        The non-empty value of the variable.

    Raises:
        RuntimeError: If the variable is missing or empty.
    """
    value = os.environ.get(name) or get().get(name)
    if not value:
        raise RuntimeError(
            f"Missing setting {name}: add it to the .credentials file (see .credentials.example)"
        )
    return value
