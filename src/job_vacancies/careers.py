"""Career paths that the user compares: AI architect, leader of classic ML and leader of AI.

Each vacancy goes to one path at most, by its title, its level and the kind of AI it asks for. The
rules only see the title and the snippet, so some vacancies are in the wrong path or in none.
"""

import re
from dataclasses import dataclass

import pandas as pd

from job_vacancies import enrichment, remote
from job_vacancies.text import normalize_text


@dataclass(frozen=True)
class Path:
    """A career path, with its texts for the dashboard: ``name`` is also its value in the tables."""

    key: str
    name: str
    definition: str


ARCHITECT = Path(
    "arquitecto",
    "Arquitecto de IA",
    "puestos de IA con «arquitecto», «architect», «plataforma» o «platform» en el título",
)
ML_LEADER = Path(
    "lider-ml",
    "Líder de DS",
    "data scientist o ML/AI engineer de nivel senior, lead o principal, con tipo de IA «ML clásico» "
    "o «híbrida»; los data scientist de nivel lead o principal entran también si no lo aclaran",
)
AI_LEADER = Path(
    "lider-ia",
    "Líder de IA",
    "puestos de IA de nivel lead (AI Lead, Head of AI, Data & AI Manager…) o de coordinación, "
    "salvo los de solo ML clásico",
)
PATHS = (ARCHITECT, ML_LEADER, AI_LEADER)
NO_PATH = "Sin camino"
_NAMES = {path.key: path.name for path in PATHS}

_AI_ROLE = "ML/AI engineer"
_ROLES = (_AI_ROLE, "data scientist")
_ARCHITECT_TITLE = re.compile(r"arquitect|architect|\bplatforms?\b|\bplataformas?\b")
_COORDINATION_TITLE = re.compile(r"\b(coordinador|coordinator|responsable|jef[ea])\b")
# From the highest, to keep the clearest level of the copies of an ad
_LEVELS = ("principal", "lead", "senior", "medio", "junior")


def path_of(title: str, role: str, level: str, ai_kind: str) -> str:
    """Path of a vacancy.

    Args:
        title: Its title, as published.
        role: Role (``enrichment``).
        level: Seniority.
        ai_kind: Kind of AI.

    Returns:
        The key of the path, or ``""`` if it is in none.
    """
    text = normalize_text(title)
    if level == "junior" or role not in _ROLES:
        return ""
    if role == _AI_ROLE and _ARCHITECT_TITLE.search(text):
        return ARCHITECT.key
    leads = level == "lead" or _COORDINATION_TITLE.search(text) is not None
    if role == _AI_ROLE and leads and ai_kind != enrichment.AI_CLASSIC:
        return AI_LEADER.key
    classic = ai_kind in (enrichment.AI_CLASSIC, enrichment.AI_HYBRID)
    if role == "data scientist" and level in ("lead", "principal"):
        # So few that none is left out for not saying the kind of AI, unless it is only generative
        classic = ai_kind != enrichment.AI_GENERATIVE
    if classic and level in ("senior", "lead", "principal"):
        return ML_LEADER.key
    return ""


def _joined_kind(kinds: pd.Series) -> str:
    """Kind of AI of an ad from those of its copies: each one can show another part of the text."""
    found = set(kinds)
    if enrichment.AI_HYBRID in found or {enrichment.AI_CLASSIC, enrichment.AI_GENERATIVE} <= found:
        return enrichment.AI_HYBRID
    for kind in (enrichment.AI_CLASSIC, enrichment.AI_GENERATIVE, enrichment.AI_UNCLEAR):
        if kind in found:
            return kind
    return ""


def _vacancy_keys(ads: pd.DataFrame) -> pd.Series:
    """Text that is the same in all the copies of an ad: its company and its title."""
    # Without a company there is no way to know whether two ads are the same
    company = ads["company"].astype(object).fillna("id " + ads["id"].astype(str)).astype(str)
    return company + "|" + ads["title"].map(lambda title: normalize_text(str(title)))


def add_path(ads: pd.DataFrame) -> pd.DataFrame:
    """Add the column ``career``: the name of the path of each ad, or :data:`NO_PATH`.

    All the copies of an ad have the path of their vacancy (:func:`vacancies`), so that the lists
    and the comparison of the paths agree.

    Args:
        ads: Enriched ads with ``area`` and, optionally, ``ai_training``.
    """
    # The rest of the roles, most of the ads, have no path
    candidates = ads[ads["role"].isin(_ROLES)] if len(ads) else ads
    if candidates.empty:
        return ads.assign(career=pd.Series(NO_PATH, index=ads.index, dtype=object))
    found = vacancies(candidates)
    paths = dict(zip(_vacancy_keys(found), found["path"].map(_NAMES), strict=True))
    career = _vacancy_keys(candidates).map(paths).reindex(ads.index).astype(object).fillna(NO_PATH)
    if "ai_training" in ads:
        career = career.mask(ads["ai_training"].astype(bool), NO_PATH)
    return ads.assign(career=career)


def vacancies(ads: pd.DataFrame) -> pd.DataFrame:
    """One row per vacancy with its path, joining what each copy of the ad says.

    The copies have the same company and title. The latest one is kept, preferably of Madrid, with
    the skills of all of them and the salary, the level and the kind of AI of those that state it.

    Args:
        ads: Enriched ads with ``area``. Those with ``ai_training``, of companies that look for
            experts to train AI, are left out: they are not jobs of any path.

    Returns:
        The vacancies, from the latest to the oldest, with the column ``path`` (may be ``""``).
    """
    data = ads[~ads["ai_training"].astype(bool)].copy() if "ai_training" in ads else ads.copy()
    if data.empty:
        return data.assign(path=pd.Series(dtype=object))
    data["_vacancy"] = _vacancy_keys(data)
    data["_remote"] = data["area"] != remote.MADRID
    data = data.sort_values(["_remote", "updated"], ascending=[True, False], kind="stable")
    rows = []
    for _, copies in data.groupby("_vacancy", sort=False):
        row = copies.iloc[0].copy()
        row["skills"] = list(dict.fromkeys(name for names in copies["skills"] for name in names))
        row["ai_kind"] = _joined_kind(copies["ai_kind"])
        row["seniority"] = next(
            (level for level in _LEVELS if level in set(copies["seniority"])), row["seniority"]
        )
        paid = copies[copies["salary_annual"].notna()]
        if pd.isna(row["salary_annual"]) and not paid.empty:
            for column in (str(c) for c in copies if str(c).startswith("salary")):
                row[column] = paid.iloc[0][column]
        row["path"] = path_of(
            str(row["title"]), str(row["role"]), str(row["seniority"]), str(row["ai_kind"])
        )
        rows.append(row)
    out = pd.DataFrame(rows).drop(columns=["_vacancy", "_remote"])
    return out.sort_values("updated", ascending=False, ignore_index=True)
