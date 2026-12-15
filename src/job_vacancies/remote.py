"""Which ads from outside Madrid can be done remotely from Spain.

Jooble has no field for it, so it is read from the title, the snippet and the location. The
clear mismatches are dropped (hybrid, a few remote days a week, remote only from another
country); the doubtful ones are kept with a label of their own, so that the user decides: those
that mention visits to the office, and those of a given city whose text only mentions remote work
in passing (often a perk: "flexible hours and remote work").
"""

import re

import pandas as pd

from job_vacancies.text import normalize_text

# Location given to the Jooble search of remote ads
SPAIN = "España"

# Values of the ``area`` column
MADRID = "Madrid"
REMOTE = "Remoto España"
REMOTE_VISITS = "Remoto España (con visitas)"
REMOTE_UNSURE = "Remoto España (sin confirmar)"

_REMOTE = re.compile(r"\bremot[oea]|teletrabajo|work from home|\bwfh\b|desde casa")
_FULLY_REMOTE = re.compile(
    r"(100\s*%|full(y)?|completamente|totalmente|integramente)[ -]*(en )?(remot|teletrabajo)"
    r"|(remot[oea]|teletrabajo) (al )?100\s*%"
)
_HYBRID = re.compile(r"hibrid|hybrid|\b[1-9]\d\s*% (de |en )?(remot|teletrabajo)")
# The text says that the job itself is remote
_REMOTE_JOB = re.compile(
    r"(modalidad|location|ubicacion|puesto|posicion|role|position|job|vacante)\b[^.]{0,25}"
    r"\b(remot[oea]|teletrabajo)|\bremote (candidate|position|role|job|contract|opportunity)"
    r"|\b(work|trabaja\w*) (en )?(remotely|remoto)"
)

_FEW = r"\b([1-4]|un|uno|dos|tres|cuatro|one|two|three|four)"
# "2 días por semana", "2x/week", "3 días de teletrabajo", "two days in the office"
_FEW_DAYS = re.compile(
    rf"{_FEW}\s*(x|dias?|days?|veces|times)\b[^.]{{0,25}}\b(semana|semanal(es)?|week|weekly|wk)\b"
    rf"|{_FEW}\s*(dias?|days?) (de |en |in |of |from |at )*(la |the )?"
    r"(teletrabajo|remot[oe]|casa|home|oficina|office)(?!.{0,12}(mes|month|trimestre|quarter))"
)

_COUNTRIES = (
    r"(uk|united kingdom|reino unido|england|us|usa|u\.s\.|united states|estados unidos|canada"
    r"|germany|alemania|france|francia|portugal|ireland|irlanda|italy|italia|poland|polonia"
    r"|netherlands|switzerland|suiza|latam|latin america|latinoamerica|mexico|argentina"
    r"|colombia|chile|peru|brazil|brasil|india)"
)
_FROM = r"[ ,:|(–-]*((only )?(in|from|within|desde|en)[ ]+)?(the |el |los )?"
_ABROAD = re.compile(
    rf"\b{_COUNTRIES}[ -]*(based |only )?remote"
    rf"|\b(remote|remot[oa]|teletrabajo){_FROM}{_COUNTRIES}\b"
)
_IN_SPAIN = re.compile(
    r"\b(remot[oea]\w*|teletrabajo)\b.{0,40}\b(spain|espana)\b"
    r"|\b(spain|espana)\b.{0,20}\b(remot[oea]|teletrabajo)"
    r"|\b(from|desde|in|en) (cualquier (punto|lugar|parte) de )?(spain|espana)\b"
)

_VISITS = re.compile(
    r"asistencia (puntual|ocasional)|visitas? (puntual|ocasional|a (la )?oficina|a cliente)"
    r"|(puntual|ocasional)(es|mente)?.{0,25}(oficina|presencial|desplaza|viaj)"
    r"|(oficina|presencial\w*|desplaza\w*|viajes?|viajar).{0,25}(puntual|ocasional)"
    r"|occasional(ly)?.{0,25}(visit|travel|office|on-?site)"
    r"|\b(vez|veces|dias?|once|twice|days?) (al|a|per) (mes|month|trimestre|quarter)\b"
)


def remote_area(title: object, snippet: object, location: object) -> str | None:
    """Classify an ad found by the search of remote jobs in Spain.

    Args:
        title: Title of the ad.
        snippet: Snippet of the ad.
        location: Location of the ad (a city, ``España`` or ``Teletrabajo``).

    Returns:
        ``REMOTE``, ``REMOTE_VISITS``, ``REMOTE_UNSURE``, or ``None`` if the ad is not remote from Spain or is in
        Madrid, which has its own search.
    """
    place = "" if pd.isna(location) else normalize_text(str(location))
    parts = [str(part) for part in (title, snippet) if isinstance(part, str)]
    text = normalize_text(" | ".join(parts))
    if "madrid" in place or not (_REMOTE.search(text) or _REMOTE.search(place)):
        return None
    if _FEW_DAYS.search(text) or (_HYBRID.search(text) and not _FULLY_REMOTE.search(text)):
        return None
    if _ABROAD.search(text) and not _IN_SPAIN.search(text):
        return None
    if _VISITS.search(text):
        return REMOTE_VISITS
    # Without a city ("España", "Teletrabajo") the ad is not tied to an office
    no_city = place in ("", "espana", "spain") or bool(_REMOTE.search(place))
    in_title = isinstance(title, str) and bool(_REMOTE.search(normalize_text(title)))
    sure = no_city or in_title or _FULLY_REMOTE.search(text) or _REMOTE_JOB.search(text)
    return REMOTE if sure else REMOTE_UNSURE


def add_area(ads: pd.DataFrame) -> pd.DataFrame:
    """Add the ``area`` column: Madrid or one of the kinds of remote.

    It is computed when the ads are analysed, so a change in the rules also applies to the ads
    already saved.

    Args:
        ads: Ads with ``title``, ``snippet``, ``location`` and, if they come from several
            searches, ``query_location``.

    Returns:
        A copy with ``area``, without the remote ads that the current rules drop.
    """
    if "query_location" not in ads:
        return ads.assign(area=MADRID)
    area = [
        remote_area(title, snippet, location) if searched == SPAIN else MADRID
        for title, snippet, location, searched in zip(
            ads["title"], ads["snippet"], ads["location"], ads["query_location"], strict=True
        )
    ]
    out = ads.assign(area=pd.Series(area, index=ads.index, dtype=object))
    return out[out["area"].notna()].reset_index(drop=True)
