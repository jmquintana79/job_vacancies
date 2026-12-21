"""Professional areas of the user, studied apart: data and AI, and cybersecurity.

The market of each area is different, so they are never added up in a chart or a ranking. The jobs
that join both (:data:`BOTH`) are part of cybersecurity, with a tag; those with a role of data also
count in data and AI.
"""

from collections.abc import Callable
from dataclasses import dataclass

import pandas as pd

from job_vacancies.analysis import DATA_SCIENCE_ROLES
from job_vacancies.enrichment import CYBER_ROLE
from job_vacancies.sources.jooble import CYBER_SEARCHES


@dataclass(frozen=True)
class Area:
    """An area, with its texts for the dashboards.

    Attributes:
        key: Prefix of its anchors in the page.
        name: Name shown to the user.
        jobs: Jobs that the rankings and the lists of ads are about.
        definition: What it includes, in one or two sentences.
        market: Mask of the ads of the charts, from enriched ads.
        target: Mask of the ads of the rankings and the lists.
        single_role: Nearly every ad has the same role, so comparing roles makes no sense.
        about_cyber: The skill "Ciberseguridad" is the area itself.
    """

    key: str
    name: str
    jobs: str
    definition: str
    market: Callable[[pd.DataFrame], pd.Series]
    target: Callable[[pd.DataFrame], pd.Series]
    single_role: bool = False
    about_cyber: bool = False


def _is_data(ads: pd.DataFrame) -> pd.Series:
    """Ads of the searches of data jobs, plus the target jobs that the cybersecurity ones found.

    The rest of what the latter find (programmers, architects of buildings...) is noise.
    """
    from_cyber = (
        ads["query_keywords"].isin(CYBER_SEARCHES)
        if "query_keywords" in ads
        else pd.Series(False, index=ads.index)
    )
    return (ads["role"] != CYBER_ROLE) & (~from_cyber | _is_data_target(ads))


def _is_data_target(ads: pd.DataFrame) -> pd.Series:
    return ads["role"].isin(DATA_SCIENCE_ROLES)


def _is_cyber(ads: pd.DataFrame) -> pd.Series:
    return (ads["role"] == CYBER_ROLE) | _is_both(ads)


def _is_both(ads: pd.DataFrame) -> pd.Series:
    return ads["cyber_data"].astype(bool)


DATA = Area(
    "datos",
    "Datos e IA",
    "ciencia de datos, IA y análisis",
    "Ofertas de las búsquedas de «data scientist». Los rankings y las listas son de los roles "
    "data scientist, ML/AI engineer y data analyst.",
    _is_data,
    _is_data_target,
)
CYBER = Area(
    "ciber",
    "Ciberseguridad",
    "ciberseguridad",
    "Puestos de ciberseguridad en cualquier empresa, según el título: analista SOC, consultoría "
    "GRC, pentesting, security engineer, gestión de identidades… No entran la seguridad física, la "
    "prevención de riesgos ni las ventas. Incluye los que la juntan con datos o IA, con la etiqueta "
    "«ciber + datos»; los que tienen un rol de datos también cuentan en Datos e IA.",
    _is_cyber,
    _is_cyber,
    single_role=True,
    about_cyber=True,
)
# Not an area of its own (a choice of the user): a part of CYBER with its own list of ads
BOTH = Area(
    "ambas",
    "Ciberseguridad + datos",
    "ciberseguridad y datos a la vez",
    "Puestos que juntan los dos mundos: el título habla de ciberseguridad y de ciencia de datos, IA "
    "o ingeniería de datos, o habla de una y el extracto describe la otra como parte del trabajo.",
    _is_both,
    _is_both,
    about_cyber=True,
)
AREAS = (DATA, CYBER)
