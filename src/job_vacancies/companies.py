"""Company names unified across ads and their business sector.

Jooble writes the same company in several ways ("Johnson & Johnson España", "Johnson &
Johnson"), so the names are reduced to a canonical one and kept in a versioned table,
``reference/companies.csv``, together with the sector. The sector comes, in this order, from:

1. A list of recruiters and temporary work agencies (their ads are for a hidden client).
2. Wikidata: the "industry" property (P452) of the company, mapped to :data:`SECTORS`.
3. Keywords in the company name ("banco", "seguros", "energía"...).

Whatever is left stays as :data:`NOT_CLASSIFIED`. The keywords that the user adds in
``reference/sector_keywords.csv`` (see ``sector_keywords.py``) win over all of them. Rows whose
source is ``manual`` are never changed, so the table can be fixed by hand.
"""

import logging
import re
import time
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
import requests
from rapidfuzz import fuzz

from job_vacancies import sector_keywords
from job_vacancies.config import REFERENCE_DIR
from job_vacancies.enrichment import normalize_text

logger = logging.getLogger(__name__)

COMPANIES_FILE = REFERENCE_DIR / "companies.csv"
COLUMNS = [
    "company", "key", "aliases", "sector", "source", "wikidata_id", "industries", "updated"
]  # fmt: skip
ALIAS_SEP = " | "

NOT_CLASSIFIED = "sin clasificar"
RECRUITER = "Recruiter / ETT"
SUSTAINABILITY = "Sostenibilidad y medioambiente"
MANUAL = "manual"
USER_KEYWORD = "user keyword"

# Minimum rapidfuzz token_sort_ratio to treat two normalised names as the same company.
# token_sort (not token_set) so that "digital" does not swallow "grupo digital".
MATCH_THRESHOLD = 90

# Legal forms and geographic tails that do not identify the company
_SUFFIXES = (
    r"s\.?\s?l\.?\s?u?\.?|s\.?\s?a\.?\s?u?\.?|s\.?\s?l\.?\s?l\.?|s\.?\s?coop\.?|ltd\.?|limited"
    r"|inc\.?|corp\.?|corporation|gmbh|ag|b\.?v\.?|n\.?v\.?|plc|llc|spa|sas|srl"
    r"|espana|spain|iberia|iberica|europe|europa|emea|group|grupo|holding|sociedad anonima"
)
_CODE_PREFIX = re.compile(r"^\d+[\s_]+")
_SUFFIX_RE = re.compile(rf"(?:[\s,.-]+(?:{_SUFFIXES}))+\s*$")


@dataclass(frozen=True)
class SectorRule:
    """A sector and the regex that detects it in a name or a Wikidata industry label."""

    sector: str
    pattern: str


# Order matters: the first rule that matches wins (insurance before banking, recruiters
# before consulting, consulting before technology, defence before industry, industry before
# energy).
SECTOR_RULES: tuple[SectorRule, ...] = (
    SectorRule(
        RECRUITER,
        r"recruit|staffing|headhunt|seleccion de personal|empresa de trabajo temporal"
        r"|employment agency|temporary work|human resource|recursos humanos|\bett\b",
    ),
    # Physical security: guards, alarms, cash in transit. "security industry" is its Wikidata label
    SectorRule(
        "Seguridad",
        r"^security industry|private security|security guard|cash-in-transit|\bvigilancia"
        r"|(?<!ciber)seguridad\b(?! social| informatica| de la informacion)",
    ),
    # "Security" alone, in a company name, is almost always cybersecurity
    SectorRule(
        "Ciberseguridad",
        r"cyber|ciberseg|seguridad (?:informatica|de la informacion)|(?<!social )\bsecurity\b",
    ),
    # Not "seguridad": it has a sector of its own
    SectorRule("Seguros", r"segur(?!id)|insur|reaseg|reinsur|mutua\b|assicuraz"),
    SectorRule(
        "Banca y finanzas",
        r"\bbanc|\bbank|financ|credit|payment|\bpagos?\b|fintech|invest|asset management"
        r"|capital market|bolsa|stock exchange|caixa|wealth|monetary",
    ),
    SectorRule(
        "Salud y farma",
        r"pharma|farma|health|salud|hospital(?!ity)|medic|biotec|biolog|clinic|laborator|diagnost",
    ),
    # Environment, climate, earth sciences and agriculture; "climate" and not "climatización"
    SectorRule(
        SUSTAINABILITY,
        r"sustainab|sostenib|environmental|medio ?ambient|\bclimate\b|agricult|agribusiness"
        r"|agronom|geophysic|geofisic|meteorolog",
    ),
    SectorRule(
        "Defensa y aeroespacial",
        r"aerospace|aeroespac|aircraft construction|aviation|spaceflight|space industry"
        r"|arms industry|defen[cs]",
    ),
    SectorRule(
        "Industria y automoción",
        r"automo|vehicle|vehicul|manufactur|chemical|quimic|steel|acero|machinery|maquinaria|navigation|industrial|\bindustrias?\b|air conditioning"
        r"|hvac",
    ),
    SectorRule(
        "Energía y utilities",
        r"energ|electric|petrol|\boil\b|natural gas|renewabl|renovabl|utilit|solar|eolic"
        r"|wind power|water supply|aguas?\b",
    ),
    SectorRule("Telecomunicaciones", r"telecom|telefon|mobile network|operador movil"),
    SectorRule(
        "Consultoría y servicios IT",
        r"consult|it service|information technology service|servicios it|outsourcing"
        r"|professional services|auditor|business process|technical stud",
    ),
    SectorRule(
        "Tecnología y software",
        r"software|technolog|tecnolog|internet|saas|cloud|semiconductor|computer|informatic"
        r"|artificial intelligence|inteligencia artificial|electronics|digital",
    ),
    SectorRule(
        "Retail y consumo",
        r"retail|comercio|supermarket|supermercad|fashion|moda\b|consumer|food|alimenta|tobacco"
        r"|beverage|bebida|e-commerce|ecommerce|cosmetic|grandes almacenes|department store",
    ),
    SectorRule(
        "Transporte y logística",
        r"transport|logist|airline|aerolin|railway|ferrocarril|shipping|courier|mensajer"
        r"|delivery|mobility|movilidad|airport|aeropuert",
    ),
    SectorRule(
        "Medios y entretenimiento",
        r"\bmedia\b|medios|entertainment|entretenimiento|publicidad|advertis|marketing"
        r"|television|broadcast|music|sport|deport|gambling|betting|apuestas|publishing"
        r"|video game",
    ),
    SectorRule(
        "Sector público y educación",
        r"public administration|government|gobierno|ministerio|ayuntamiento|universi"
        r"|educa|research institute|school|escuela",
    ),
    SectorRule(
        "Inmobiliaria y construcción",
        r"real estate|inmobil|construc|property|infraestructur|infrastructure",
    ),
    SectorRule(
        "Turismo y hostelería",
        r"touris|turism|hotel|hostel|hospitality|travel|viaje|restaur|catering",
    ),
)

SECTORS: tuple[str, ...] = (*(rule.sector for rule in SECTOR_RULES), "Otros", NOT_CLASSIFIED)
# The sectors that a user keyword can give
USER_SECTORS: tuple[str, ...] = SECTORS[:-1]

# Recruiters and temporary work agencies (normalised names): their ads hide the client, so
# the sector says nothing about where the job is.
RECRUITERS: tuple[str, ...] = (
    "adecco",
    "experis",
    "gi group",
    "hays",
    "harvey nash",
    "hudson",
    "manpower",
    "manpowergroup",
    "michael page",
    "nigel frank",
    "page personnel",
    "pagegroup",
    "randstad",
    "robert half",
    "robert walters",
    "spring professional",
    "talent search people",
)


def normalize_company(name: str) -> str:
    """Reduce a company name to a key: lower case, no accents, no legal form or country.

    Args:
        name: Company name as published.

    Returns:
        The key, e.g. ``"johnson & johnson"`` for ``"Johnson & Johnson España, S.L."``.
    """
    text = normalize_text(name)
    # Some portals prefix an internal code: "1609 Roche Farma", "302_MstarEurServSL ..."
    text = _CODE_PREFIX.sub("", text)
    text = re.sub(r"[\"'()]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    previous = None
    # Several tails can be stacked ("Grupo X Iberia, S.L.")
    while previous != text:
        previous = text
        text = _SUFFIX_RE.sub("", text).strip(" ,.-")
    return text or normalize_text(name).strip()


def sector_from_text(text: str) -> str | None:
    """First sector whose rule matches the text, or ``None``.

    Args:
        text: A company name or a Wikidata industry label.

    Returns:
        The sector, or ``None`` if no rule matches.
    """
    normalized = normalize_text(text)
    for rule in SECTOR_RULES:
        if re.search(rule.pattern, normalized):
            return rule.sector
    return None


def is_recruiter(key: str) -> bool:
    """Whether a normalised company name belongs to a known recruiter.

    Args:
        key: Normalised name (:func:`normalize_company`).

    Returns:
        ``True`` for the recruiters in :data:`RECRUITERS`.
    """
    return any(key == name or key.startswith(name + " ") for name in RECRUITERS)


# %% Wikidata

WIKIDATA_API = "https://www.wikidata.org/w/api.php"
# Wikimedia asks for a descriptive User-Agent; no personal data in it
USER_AGENT = "job-vacancies (personal job market analysis; python-requests)"
TIMEOUT = 20
SEARCH_LIMIT = 5
# Wikidata answers 429 to fast anonymous clients: pause between calls and honour Retry-After
PAUSE_SECONDS = 1.0
MAX_RETRIES = 2
MAX_RETRY_WAIT = 60
BATCH = 50


@dataclass
class WikidataResult:
    """What a batch lookup found and which names it could not query (network errors)."""

    found: dict[str, tuple[str, list[str]]]
    not_queried: set[str]


# Batch lookup: company names -> their Wikidata id and industry labels
Lookup = Callable[[list[str]], WikidataResult]


def _wikidata(params: dict[str, str]) -> dict[str, Any]:
    """GET the Wikidata API, pausing first and retrying after a 429."""
    for attempt in range(MAX_RETRIES + 1):
        time.sleep(PAUSE_SECONDS)
        response = requests.get(
            WIKIDATA_API,
            params={**params, "format": "json"},
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT,
        )
        if response.status_code == 429 and attempt < MAX_RETRIES:
            wait = min(int(response.headers.get("Retry-After", "10")), MAX_RETRY_WAIT)
            logger.info("Wikidata asks to wait %d s", wait)
            time.sleep(wait)
            continue
        response.raise_for_status()
        data: dict[str, Any] = response.json()
        return data
    raise requests.HTTPError("Wikidata kept answering 429")  # pragma: no cover


def _entities(ids: list[str], props: str) -> dict[str, Any]:
    """Wikidata entities by id, :data:`BATCH` per request."""
    entities: dict[str, Any] = {}
    for start in range(0, len(ids), BATCH):
        data = _wikidata(
            {
                "action": "wbgetentities",
                "ids": "|".join(ids[start : start + BATCH]),
                "props": props,
                "languages": "en|es",
            }
        )
        entities.update(data.get("entities", {}))
    return entities


def _claim_ids(entity: dict[str, Any], prop: str) -> list[str]:
    ids = []
    for claim in entity.get("claims", {}).get(prop, []):
        value = claim.get("mainsnak", {}).get("datavalue", {}).get("value", {})
        if isinstance(value, dict) and "id" in value:
            ids.append(str(value["id"]))
    return ids


def _candidates(name: str) -> list[str]:
    """Wikidata items whose label or alias is the same company as ``name``."""
    key = normalize_company(name)
    found = _wikidata(
        {
            "action": "wbsearchentities",
            "search": key,
            "language": "en",
            "type": "item",
            "limit": str(SEARCH_LIMIT),
        }
    )
    return [
        str(item["id"])
        for item in found.get("search", [])
        if fuzz.token_sort_ratio(
            key, normalize_company(str(item.get("match", {}).get("text") or item.get("label")))
        )
        >= MATCH_THRESHOLD
    ]


def wikidata_lookup(names: list[str]) -> WikidataResult:
    """Find companies in Wikidata and return their id and industry labels.

    One search per name, then the claims and the industry labels in batches. Only candidates
    that are the same company (fuzzy ratio >= :data:`MATCH_THRESHOLD` on the normalised name)
    and have an industry (P452) are accepted, so people, places and homonyms are left out.
    A network error stops the searches: the remaining names are reported as not queried.

    Args:
        names: Company names.

    Returns:
        The companies found and the names that could not be queried.
    """
    candidates: dict[str, list[str]] = {}
    not_queried: set[str] = set()
    for i, name in enumerate(names):
        try:
            candidates[name] = _candidates(name)
        except requests.RequestException as error:
            logger.warning("Wikidata unavailable (%s): keywords only for the rest", error)
            not_queried = set(names[i:])
            break
        if (i + 1) % 25 == 0:
            logger.info("Wikidata: %d of %d companies searched", i + 1, len(names))
    found: dict[str, tuple[str, list[str]]] = {}
    try:
        ids = sorted({qid for qids in candidates.values() for qid in qids})
        claims = _entities(ids, "claims")
        industries = {qid: _claim_ids(claims.get(qid, {}), "P452") for qid in ids}
        label_ids = sorted({i for values in industries.values() for i in values})
        labels = {
            qid: str((entity.get("labels", {}).get("en") or entity["labels"]["es"])["value"])
            for qid, entity in _entities(label_ids, "labels").items()
            if entity.get("labels")
        }
    except requests.RequestException as error:
        logger.warning("Wikidata unavailable (%s): keywords only", error)
        return WikidataResult({}, set(names))
    for name, qids in candidates.items():
        for qid in qids:
            if industries.get(qid):
                found[name] = (qid, [labels[i] for i in industries[qid] if i in labels])
                break
    return WikidataResult(found, not_queried)


def sector_from_industries(labels: list[str]) -> str:
    """Sector of a list of Wikidata industry labels: the one most labels map to.

    Ties go to the rule listed first, so a company that is as much "financial services" as
    "insurance" is an insurer, whatever the order Wikidata lists them in.

    Args:
        labels: Industry labels, e.g. ``["pharmaceutical industry"]``.

    Returns:
        The sector, or ``"Otros"`` if no label maps.
    """
    votes = Counter(sector for sector in map(sector_from_text, labels) if sector)
    if not votes:
        return "Otros"
    order = [rule.sector for rule in SECTOR_RULES]
    return min(votes, key=lambda sector: (-votes[sector], order.index(sector)))


# %% Table


def load(path: Path = COMPANIES_FILE) -> pd.DataFrame:
    """Read the companies table (empty if it does not exist yet).

    Args:
        path: CSV file.

    Returns:
        One row per canonical company, with :data:`COLUMNS`.
    """
    if not path.is_file():
        return pd.DataFrame(columns=COLUMNS)
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    return table.reindex(columns=COLUMNS, fill_value="")


def save(table: pd.DataFrame, path: Path = COMPANIES_FILE) -> Path:
    """Write the companies table sorted by name, so its diffs are easy to review.

    Args:
        table: Companies table.
        path: CSV file.

    Returns:
        The path written.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    table = table.assign(_order=table["company"].str.lower()).sort_values("_order")
    table.drop(columns="_order")[COLUMNS].to_csv(path, index=False)
    return path


def _find(key: str, keys: list[str]) -> int | None:
    """Position of the same company among the known keys (exact, then fuzzy)."""
    if key in keys:
        return keys.index(key)
    best, score = None, 0.0
    for i, known in enumerate(keys):
        ratio = fuzz.token_sort_ratio(key, known)
        if ratio >= MATCH_THRESHOLD and ratio > score:
            best, score = i, ratio
    return best


def classify(
    name: str, key: str, wikidata: tuple[str, list[str]] | None
) -> tuple[str, str, str, str]:
    """Sector of one company: recruiter list, then Wikidata, then keywords in the name.

    Args:
        name: Company name.
        key: Its normalised name.
        wikidata: Its Wikidata id and industry labels, if found.

    Returns:
        ``(sector, source, wikidata id, industries)``; the industries are the Wikidata labels
        joined with ``ALIAS_SEP``, kept so that the mapping can be checked and redone.
    """
    if is_recruiter(key):
        return RECRUITER, "recruiters", "", ""
    if wikidata is not None:
        qid, labels = wikidata
        return sector_from_industries(labels), "wikidata", qid, ALIAS_SEP.join(labels)
    sector = sector_from_text(name)
    if sector:
        return sector, "keywords", "", ""
    return NOT_CLASSIFIED, "", "", ""


def _apply_user_keywords(rows: list[dict[str, str]], today: date) -> list[str]:
    """Give the rows the sector of the user keywords, in place.

    A row whose keyword was removed goes back to its automatic sector, without asking Wikidata
    again: its industries are kept in the row.

    Returns:
        The companies whose sector changed.
    """
    keywords = sector_keywords.load()
    changed = []
    for row in rows:
        if row["source"] == MANUAL:
            continue
        match = sector_keywords.find([row["company"], *row["aliases"].split(ALIAS_SEP)], keywords)
        if match is not None:
            sector, source = match.sector, USER_KEYWORD
        elif row["source"] == USER_KEYWORD:
            labels = [label for label in row["industries"].split(ALIAS_SEP) if label]
            wikidata = (row["wikidata_id"], labels) if row["wikidata_id"] else None
            sector, source, *_ = classify(row["company"], row["key"], wikidata)
        else:
            continue
        if (sector, source) != (row["sector"], row["source"]):
            if sector != row["sector"]:
                changed.append(row["company"])
            row.update(sector=sector, source=source, updated=today.isoformat())
    return changed


def apply_user_keywords(path: Path = COMPANIES_FILE, today: date | None = None) -> list[str]:
    """Update the saved table with the current user keywords, without any request.

    Args:
        path: Companies CSV.
        today: Date written in ``updated`` (default: today).

    Returns:
        The companies whose sector changed.
    """
    rows = [{str(k): str(v) for k, v in row.items()} for row in load(path).to_dict("records")]
    changed = _apply_user_keywords(rows, today or date.today())
    if rows:
        save(pd.DataFrame(rows, columns=COLUMNS), path)
    return changed


def update(
    names: Iterable[object],
    path: Path = COMPANIES_FILE,
    force: bool = False,
    lookup: Lookup | None = wikidata_lookup,
    today: date | None = None,
) -> pd.DataFrame:
    """Add the new company names to the table and classify the new companies.

    A name that matches a known company (same or very similar key) becomes one more alias.
    Only the new companies are classified, unless ``force``; ``manual`` rows never change.

    Args:
        names: Company names as published (repeated, empty and missing names are fine).
        path: Companies CSV.
        force: Classify every company again, except the ``manual`` ones.
        lookup: Wikidata batch lookup, or ``None`` to use only the recruiters and keywords.
        today: Date written in ``updated`` (default: today).

    Returns:
        The updated table (also saved).
    """
    today = today or date.today()
    table = load(path)
    rows: list[dict[str, str]] = [
        {str(k): str(v) for k, v in row.items()} for row in table.to_dict("records")
    ]
    keys = [row["key"] for row in rows]
    known = {alias for row in rows for alias in row["aliases"].split(ALIAS_SEP) if alias}
    pending: set[int] = set(range(len(rows))) if force else set()

    for name in dict.fromkeys(str(n).strip() for n in names if isinstance(n, str)):
        if not name or name in known:
            continue
        known.add(name)
        key = normalize_company(name)
        position = _find(key, keys)
        if position is None:
            rows.append(
                {"company": name, "key": key, "aliases": name, "sector": NOT_CLASSIFIED,
                 "source": "", "wikidata_id": "", "industries": "", "updated": ""}
            )  # fmt: skip
            keys.append(key)
            pending.add(len(rows) - 1)
        else:
            row = rows[position]
            row["aliases"] += ALIAS_SEP + name
            # Show the name without a portal code ("Lilly" rather than "254 Lilly S.A.U")
            if _CODE_PREFIX.match(row["company"]) and not _CODE_PREFIX.match(name):
                row["company"] = name

    todo = [i for i in sorted(pending) if rows[i]["source"] != MANUAL]
    to_search = [rows[i]["company"] for i in todo if not is_recruiter(rows[i]["key"])]
    result = lookup(to_search) if lookup is not None and to_search else WikidataResult({}, set())
    for i in todo:
        row = rows[i]
        if row["company"] in result.not_queried and row["wikidata_id"]:
            continue  # a failed retry must not undo an earlier Wikidata match
        sector, source, qid, labels = classify(
            row["company"], row["key"], result.found.get(row["company"])
        )
        row.update(
            sector=sector, source=source, wikidata_id=qid, industries=labels,
            updated=today.isoformat(),
        )  # fmt: skip

    _apply_user_keywords(rows, today)
    table = pd.DataFrame(rows, columns=COLUMNS)
    save(table, path)
    missing = int((table["sector"] == NOT_CLASSIFIED).sum())
    logger.info(
        "Companies: %d in %s, %d classified now (%d from Wikidata), %d %s",
        len(table), path.name, len(todo), len(result.found), missing, NOT_CLASSIFIED,
    )  # fmt: skip
    if result.not_queried:
        logger.warning(
            "%d companies were not searched in Wikidata: run invoke collect.companies --force "
            "later", len(result.not_queried),
        )  # fmt: skip
    return table


def lookup_table(table: pd.DataFrame) -> pd.DataFrame:
    """Alias -> canonical company and sector, to join with the ads.

    Args:
        table: Companies table (:func:`load`).

    Returns:
        Columns ``alias``, ``company_name`` and ``sector``.
    """
    rows = [
        {"alias": alias, "company_name": row["company"], "sector": row["sector"] or NOT_CLASSIFIED}
        for row in table.to_dict("records")
        for alias in str(row["aliases"]).split(ALIAS_SEP)
        if alias
    ]
    return pd.DataFrame(rows, columns=["alias", "company_name", "sector"])


def add_sector(ads: pd.DataFrame, table: pd.DataFrame) -> pd.DataFrame:
    """Replace each ad's company with its canonical name and add its sector.

    Args:
        ads: Ads with a ``company`` column.
        table: Companies table (:func:`load`).

    Returns:
        The ads with ``company`` canonical and a ``sector`` column (:data:`NOT_CLASSIFIED`
        for companies not in the table yet).
    """
    mapping = lookup_table(table).drop_duplicates("alias").set_index("alias")
    names = ads["company"].map(lambda c: c.strip() if isinstance(c, str) else c)
    # object dtype: with an empty table the mapped columns would be all-NaN floats
    canonical = names.map(mapping["company_name"]).astype(object)
    sector = names.map(mapping["sector"]).astype(object)
    return ads.assign(
        company=canonical.where(canonical.notna(), ads["company"]),
        sector=sector.where(sector.notna(), NOT_CLASSIFIED),
    )
