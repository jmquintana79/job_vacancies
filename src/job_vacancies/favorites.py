"""Target companies of the user, for a closer study.

They are the ``favorite`` column of the companies table, but saved apart, in
``data/processed/favorite_companies.csv``: ``reference/companies.csv`` is versioned in a public
repository and the list of targets is private. Being apart, nothing that rebuilds the companies
table can lose them.

The same employer often publishes under several names ("Santander", "Banco Santander SA"). Each
favorite has a ``group``, the name under which its variants are studied as one company.
"""

from collections.abc import Iterable
from datetime import date
from pathlib import Path

import pandas as pd

from job_vacancies.companies import ALIAS_SEP, NOT_CLASSIFIED, RECRUITER, normalize_company
from job_vacancies.config import PROCESSED_DIR
from job_vacancies.text import normalize_text, synonyms_regex

FAVORITES_FILE = PROCESSED_DIR / "favorite_companies.csv"
COLUMNS = ["company", "key", "group", "added"]


def load(path: Path | None = None) -> pd.DataFrame:
    """Load the favorites.

    Args:
        path: Favorites CSV (default: ``FAVORITES_FILE``).

    Returns:
        Columns ``COLUMNS``; empty if there are none.
    """
    path = path or FAVORITES_FILE
    if not path.is_file():
        return pd.DataFrame(columns=COLUMNS)
    saved = pd.read_csv(path, dtype=str, keep_default_na=False)
    if "group" not in saved:
        saved["group"] = ""
    # Files without groups, or with a row added by hand
    missing = saved["group"].str.strip() == ""
    return saved.assign(
        group=saved["group"].mask(missing, _default_groups(saved, saved[~missing]))
    )[COLUMNS]


def _default_groups(companies: pd.DataFrame, saved: pd.DataFrame) -> pd.Series:
    """Group of each company: that of a variant of its name, or its own name.

    Two names are variants if the words of one are all in the other ("santander" and "sch banco
    santander"). The shortest names go first, so they give the name to the group.

    Args:
        companies: Rows with ``company`` and ``key``.
        saved: Favorites that already have a group.

    Returns:
        The groups, with the index of ``companies``.
    """
    known = [
        (set(str(key).split()), str(group))
        for key, group in zip(saved["key"], saved["group"], strict=True)
    ]
    groups: dict[object, str] = {}
    order = companies["key"].map(lambda key: len(str(key).split())).sort_values(kind="stable").index
    for label in order:
        words = set(str(companies.loc[label, "key"]).split())
        own = str(companies.loc[label, "company"])
        group = next((g for w, g in known if words and (w <= words or words <= w)), own)
        known.append((words, group))
        groups[label] = group
    return pd.Series(groups, dtype=object).reindex(companies.index)


def add_favorite(table: pd.DataFrame, path: Path | None = None) -> pd.DataFrame:
    """Add the boolean column ``favorite`` to the companies table.

    Args:
        table: Companies table (``companies.load``).
        path: Favorites CSV (default: ``FAVORITES_FILE``).

    Returns:
        A copy with ``favorite``.
    """
    saved = load(path)
    keys, names = set(saved["key"]), set(saved["company"])

    def _is_favorite(key: str, aliases: str) -> bool:
        # Also by alias: a table made again from scratch may unify the names under another key
        known = [alias for alias in aliases.split(ALIAS_SEP) if alias]
        return key in keys or any(a in names or normalize_company(a) in keys for a in known)

    pairs = zip(table["key"], table["aliases"], strict=True)
    marks = [_is_favorite(str(key), str(aliases)) for key, aliases in pairs]
    return table.assign(favorite=pd.Series(marks, index=table.index, dtype=bool))


def with_saved(table: pd.DataFrame, path: Path | None = None) -> pd.DataFrame:
    """Add to the companies table the favorites that are not in it.

    They are the names marked by hand, which only the searches by company find.

    Args:
        table: Companies table (``companies.load``).
        path: Favorites CSV (default: ``FAVORITES_FILE``).

    Returns:
        The table with a row for each of them.
    """
    saved = load(path)
    extra = saved[~saved["key"].isin(table["key"]) & ~saved["company"].isin(table["company"])]
    if extra.empty:
        return table
    rows = extra[["company", "key"]].assign(aliases=extra["company"], sector=NOT_CLASSIFIED)
    return pd.concat([table, rows], ignore_index=True)


def search(table: pd.DataFrame, text: str) -> pd.DataFrame:
    """Companies whose name, or any of its aliases, contains a text.

    Case and accents do not matter. Whole words go first ("ing" should not find "consulting");
    only if there are none, any part of the name counts.

    Args:
        table: Companies table.
        text: Text to look for.

    Returns:
        The matching rows.
    """
    wanted = normalize_text(" ".join(text.split()))
    if not wanted:
        return table.iloc[0:0]
    names = (table["company"] + ALIAS_SEP + table["aliases"]).map(normalize_text)
    regex = synonyms_regex([wanted])
    if regex is not None:
        whole = names.map(lambda name: regex.search(name) is not None).astype(bool)
        if whole.any():
            return table[whole]
    return table[names.str.contains(wanted, regex=False)]


def mark(
    companies: pd.DataFrame,
    path: Path | None = None,
    today: date | None = None,
    group: str = "",
) -> Path:
    """Save companies as favorites.

    Args:
        companies: Rows of the companies table; those already saved stay as they are.
        path: Favorites CSV (default: ``FAVORITES_FILE``).
        today: Date written in ``added`` (default: today).
        group: Company they belong to, also for those already saved; by default, the one of the
            variants of their names (see ``_default_groups``).

    Returns:
        The path written.

    Raises:
        ValueError: If one of them is a recruiter: the employer behind its ads is unknown.
    """
    recruiters = companies.loc[companies["sector"] == RECRUITER, "company"]
    if not recruiters.empty:
        raise ValueError(f"Recruiters cannot be favorites: {', '.join(recruiters)}")
    path = path or FAVORITES_FILE
    saved = load(path)
    new = companies.loc[~add_favorite(companies, path)["favorite"], ["company", "key"]]
    new = new.assign(group=_default_groups(new, saved), added=(today or date.today()).isoformat())
    table = pd.concat([saved, new], ignore_index=True)
    if group := " ".join(group.split()):
        chosen = table["key"].isin(companies["key"]) | table["company"].isin(companies["company"])
        table.loc[chosen, "group"] = group
    return _save(table, path)


def unmark(companies: pd.DataFrame, path: Path | None = None) -> Path:
    """Remove companies from the favorites.

    Args:
        companies: Rows of the companies table.
        path: Favorites CSV (default: ``FAVORITES_FILE``).

    Returns:
        The path written.
    """
    path = path or FAVORITES_FILE
    aliases: Iterable[str] = companies["aliases"].str.split(ALIAS_SEP, regex=False).explode()
    names = set(aliases) | set(companies["company"])
    keys = set(companies["key"]) | {normalize_company(name) for name in names}
    saved = load(path)
    return _save(saved[~saved["key"].isin(keys) & ~saved["company"].isin(names)], path)


def names_by_group(table: pd.DataFrame, path: Path | None = None) -> dict[str, list[str]]:
    """Names under which each favorite publishes, to search its ads and to recognise them.

    Args:
        table: Companies table (``companies.load``).
        path: Favorites CSV (default: ``FAVORITES_FILE``).

    Returns:
        Group -> its distinct names: the saved ones, their aliases in the table and the plain
        ones, without the legal form ("banco santander" for "Banco Santander SA").
    """
    names: dict[str, dict[str, str]] = {}
    for row in load(path).to_dict("records"):
        known = [str(row["company"])]
        same = (table["key"] == row["key"]) | (table["company"] == row["company"])
        for company, aliases in table.loc[same, ["company", "aliases"]].itertuples(index=False):
            known += [str(company), *str(aliases).split(ALIAS_SEP)]
        known += [normalize_company(name) for name in known]
        found = names.setdefault(str(row["group"]), {})
        for name in known:
            if name.strip():
                # The first spelling stays: the one published, with its accents
                found.setdefault(normalize_text(name.strip()), name.strip())
    return {group: list(names[group].values()) for group in sorted(names, key=normalize_text)}


def add_group(ads: pd.DataFrame, names: dict[str, list[str]]) -> pd.DataFrame:
    """Keep the ads of the favorites, with ``company`` replaced by the group.

    Args:
        ads: Ads with ``company`` as published.
        names: Names of each group (:func:`names_by_group`).

    Returns:
        The ads of the favorites; the published name goes to ``published_name``.
    """
    groups = {normalize_text(name): group for group, known in names.items() for name in known}
    published = ads["company"]
    group = published.map(
        lambda name: groups.get(normalize_text(name.strip())) if isinstance(name, str) else None
    ).astype(object)
    return ads.assign(company=group, published_name=published)[group.notna()]


def _save(table: pd.DataFrame, path: Path) -> Path:
    """Write the favorites in alphabetical order."""
    path.parent.mkdir(parents=True, exist_ok=True)
    table = table.sort_values("company", key=lambda names: names.map(normalize_text))
    table.to_csv(path, index=False, columns=COLUMNS)
    return path
