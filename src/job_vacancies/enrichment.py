"""Columns derived from the free text of the ads: role, seniority, work mode, skills, salary.

Jooble only gives a title and a short snippet (~270 characters) of each ad, so every column
here comes from keyword dictionaries: each canonical value has the synonyms (English and
Spanish) that map to it, so "IA", "AI" and "inteligencia artificial" count as the same skill.
A missing value means "not mentioned", never "not required": the snippet is a cut of the
description.

The dictionaries are the single source of truth: the dashboard legend is built from them.
"""

import re
import unicodedata
from dataclasses import dataclass

import pandas as pd

NOT_STATED = "sin dato"

# Role of the titles that match no role of the dictionary
OTHER_ROLE = "otros"


@dataclass(frozen=True)
class Term:
    """A canonical value and the regular expression of its synonyms.

    Attributes:
        name: Canonical value stored in the data and shown in the dashboards.
        pattern: Regular expression matched on the lower-case text without accents.
        examples: Synonyms shown in the dashboard legend.
        family: Group of the term (only used for skills).
    """

    name: str
    pattern: str
    examples: str
    family: str = ""


def normalize_text(text: str) -> str:
    """Lower-case the text and strip the accents, so "Híbrido" matches "hibrido".

    Args:
        text: Any text.

    Returns:
        The normalized text.
    """
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


# %% DICTIONARIES

# Checked in this order: the first match wins ("ML engineer" before "engineer")
ROLES: tuple[Term, ...] = (
    Term(
        "data scientist",
        r"data scien|cientific[oa]s?(/a)? de datos|ciencia de datos",
        "data scientist, data science, científico/a de datos",
    ),
    Term(
        "ML/AI engineer",
        r"machine learning|\bml\b|\bmlops\b|\bai engineer|\bia engineer|ingenier[oa].{0,10}"
        r"(ia|inteligencia artificial)|\bllm|genai|generative ai|agentic|\bai (developer|"
        r"specialist|architect|platform|engineer)|\b(ai|ia) & data",
        "machine learning / ML engineer, MLOps, AI engineer, ingeniero/a de IA, LLM",
    ),
    Term(
        "data engineer",
        r"data .{0,25}engineer|data engineer|ingenier.{0,20}datos|big data|\betl\b|"
        r"data (platform|pipeline)",
        "data engineer, ingeniero/a de datos, big data, ETL",
    ),
    Term(
        "data architect",
        r"architect|arquitect[oa]",
        "data architect, arquitecto/a de datos",
    ),
    Term(
        "BI",
        r"\bbi\b|business intelligence|power ?bi|tableau|qlik",
        "BI, business intelligence, Power BI developer",
    ),
    Term(
        "data analyst",
        r"analyst|analista|analytics",
        "data analyst, analista de datos, analytics",
    ),
)

# The most senior match wins: "Senior / Lead" is lead
SENIORITIES: tuple[Term, ...] = (
    Term("principal", r"\b(principal|staff|distinguished)\b", "principal, staff"),
    Term(
        "lead",
        r"\b(lead|leader|head|jef[ea]|lider|manager|director|responsable)\b",
        "lead, head of, manager, director, jefe/a, líder, responsable",
    ),
    # Before senior, which "semi senior" also contains
    Term(
        "medio",
        r"\b(semi.?senior|ssr|mid|mid.?level|mid.?senior|intermediate)\b",
        "mid-level, semi senior, ssr",
    ),
    Term(
        "senior",
        r"\b(senior|sr\.?|expert|expert[oa]|especialista|specialist)(\b|$)",
        "senior, sr., expert/experto, specialist/especialista",
    ),
    Term(
        "junior",
        r"\b(junior|jr\.?|trainee|becari[oa]|practicas|intern|internship|graduate)(\b|$)",
        "junior, jr., trainee, becario/a, prácticas, intern",
    ),
)

# Level in the snippet, only for ads whose title has none. It must be next to the word for the
# job ("buscamos un data engineer senior", "a senior data engineer"): "results to senior
# management" says nothing about the level. Lead and principal are left out because there they
# usually mean something else ("you will lead", "funciones principales").
_JOB = (
    r"(?:data|datos|engineers?|ingenier[oa]|scientists?|cientific[oa]|analyst|analista|architect"
    r"|arquitect[oa]|developer|desarrollador[a]?|consultant|consultora?|perfil|python|ml|ai|ia)"
)
_SNIPPET_LEVELS: tuple[tuple[str, str], ...] = (
    ("medio", r"(?:semi.?senior|mid.?level)"),
    ("senior", r"(?<!semi )(?<!semi-)senior"),
    ("junior", r"junior"),
)
# Ads for several openings at once ("todos los puestos de junior data scientist")
_SEVERAL_JOBS = re.compile(r"\b(puestos|posiciones|vacantes|positions|openings)\b")

# Hybrid first: "híbrido con 2 días de teletrabajo" is hybrid, not remote
WORK_MODES: tuple[Term, ...] = (
    Term(
        "híbrido",
        r"hibrid|hybrid|\d\s*dias? (de|en|a la semana en) (la )?oficina|dias presenciales",
        "híbrido, hybrid, 2 días en oficina",
    ),
    Term(
        "remoto",
        r"remot[oe]|teletrabajo|work from home|wfh|desde casa|full remote|100\s*% remote",
        "remoto, remote, teletrabajo, 100% remote, work from home",
    ),
    Term(
        "presencial",
        r"presencial|on-?site|in-office|en oficina",
        "presencial, on-site, en oficina",
    ),
)

SKILLS: tuple[Term, ...] = (
    Term(
        "python",
        r"\bpython\b|\bpandas\b|scikit|sklearn|numpy",
        "Python, pandas, scikit-learn",
        "Lenguajes",
    ),
    Term(
        "sql",
        r"\bsql\b|postgres|mysql|t-sql|pl/sql|\boracle\b",
        "SQL, PostgreSQL, MySQL",
        "Lenguajes",
    ),
    Term("r", r"(^|[\s,/(])r([\s,/).]|$)|\brstudio\b", "R, RStudio", "Lenguajes"),
    Term("scala", r"\bscala\b", "Scala", "Lenguajes"),
    Term("java", r"\bjava\b(?!script)", "Java", "Lenguajes"),
    Term(
        "machine learning",
        r"machine learning|aprendizaje automatico|\bml\b",
        "machine learning, ML, aprendizaje automático",
        "ML / IA",
    ),
    Term(
        "deep learning",
        r"deep learning|aprendizaje profundo|pytorch|tensorflow|keras|redes neuronales|"
        r"neural network",
        "deep learning, PyTorch, TensorFlow, redes neuronales",
        "ML / IA",
    ),
    Term(
        "IA generativa / LLM",
        r"genai|gen ai|generative ai|ia generativa|\bllms?\b|\bgpt|langchain|\brag\b|openai|"
        r"prompt",
        "GenAI, IA generativa, LLM, GPT, RAG, LangChain",
        "ML / IA",
    ),
    Term(
        "IA",
        r"\b(ai|ia)\b|inteligencia artificial|artificial intelligence",
        "IA, AI, inteligencia artificial (genérico)",
        "ML / IA",
    ),
    Term(
        "NLP",
        r"\bnlp\b|\bpln\b|natural language|lenguaje natural",
        "NLP, PLN, lenguaje natural",
        "ML / IA",
    ),
    Term(
        "visión por computador",
        r"computer vision|vision (por|artificial|computacional)",
        "computer vision, visión artificial",
        "ML / IA",
    ),
    Term("estadística", r"estadistic|statistic", "estadística, statistics", "ML / IA"),
    Term("spark", r"spark", "Spark, PySpark", "Ingeniería de datos"),
    Term("databricks", r"databricks", "Databricks", "Ingeniería de datos"),
    Term("airflow", r"airflow", "Airflow", "Ingeniería de datos"),
    Term("dbt", r"\bdbt\b", "dbt", "Ingeniería de datos"),
    Term("kafka", r"kafka", "Kafka", "Ingeniería de datos"),
    Term("snowflake", r"snowflake", "Snowflake", "Ingeniería de datos"),
    Term(
        "aws",
        r"\baws\b|amazon web services|sagemaker|redshift",
        "AWS, SageMaker, Redshift",
        "Cloud",
    ),
    Term("azure", r"azure", "Azure", "Cloud"),
    Term(
        "gcp",
        r"\bgcp\b|google cloud|bigquery|vertex",
        "GCP, Google Cloud, BigQuery, Vertex",
        "Cloud",
    ),
    Term("power bi", r"power ?bi", "Power BI", "BI"),
    Term("tableau", r"tableau", "Tableau", "BI"),
    Term("docker", r"docker", "Docker", "MLOps"),
    Term("kubernetes", r"kubernetes|\bk8s\b", "Kubernetes, k8s", "MLOps"),
    Term("mlops", r"mlops", "MLOps", "MLOps"),
    Term("inglés", r"ingles|english", "inglés, English", "Idiomas"),
)

# Salary bands (gross per year, euros): label and upper bound
SALARY_BANDS: tuple[tuple[str, float], ...] = (
    ("<30k", 30_000),
    ("30-40k", 40_000),
    ("40-50k", 50_000),
    ("50-60k", 60_000),
    ("60-80k", 80_000),
    (">80k", float("inf")),
)

EXPERIENCE_BANDS: tuple[tuple[str, int], ...] = (("0-2 años", 2), ("3-5 años", 5), ("6+ años", 99))

# Salaries outside this range are parsing errors or not yearly amounts
SALARY_RANGE = (10_000, 300_000)

_COMPILED: dict[str, re.Pattern[str]] = {}


def _match(term: Term, text: str) -> bool:
    """Match a term on a normalized text, compiling each pattern once."""
    pattern = _COMPILED.get(term.pattern)
    if pattern is None:
        pattern = _COMPILED[term.pattern] = re.compile(term.pattern)
    return bool(pattern.search(text))


def first_match(terms: tuple[Term, ...], text: str) -> str:
    """Return the first term whose synonyms appear in the text.

    Args:
        terms: Dictionary, in priority order.
        text: Normalized text (see ``normalize_text``).

    Returns:
        The canonical name, or ``NOT_STATED``.
    """
    for term in terms:
        if _match(term, text):
            return term.name
    return NOT_STATED


def snippet_seniority(text: str) -> str:
    """Return the level that the snippet gives to the job offered.

    Args:
        text: Normalized snippet (see ``normalize_text``).

    Returns:
        ``medio``, ``senior`` or ``junior``, or ``NOT_STATED`` when the snippet has none, has
        several or lists several openings.
    """
    found = {
        name
        for name, level in _SNIPPET_LEVELS
        if re.search(rf"\b{level}\b(?:\s+\w+)?\s+{_JOB}\b|\b{_JOB}(?:\s+\w+)?\s+{level}\b", text)
    }
    if len(found) != 1 or _SEVERAL_JOBS.search(text):
        return NOT_STATED
    return found.pop()


def find_skills(text: str) -> list[str]:
    """Return every skill mentioned in the text, in dictionary order.

    Args:
        text: Normalized text (see ``normalize_text``).

    Returns:
        Canonical skill names.
    """
    return [term.name for term in SKILLS if _match(term, text)]


# %% EXPERIENCE AND SALARY

_YEARS = re.compile(r"(\d{1,2})\s*\+?\s*(?:-|a|to)?\s*(?:\d{1,2})?\s*\+?\s*(?:anos|ano|years?|yrs)")


def experience_years(text: str) -> float | None:
    """Minimum years of experience asked, e.g. "3+ años" or "2-4 years" give 3 and 2.

    Args:
        text: Normalized text (see ``normalize_text``).

    Returns:
        The smallest plausible number found (1 to 20), or ``None``.
    """
    numbers = [int(match) for match in _YEARS.findall(text)]
    numbers = [n for n in numbers if 1 <= n <= 20]
    return float(min(numbers)) if numbers else None


def _to_number(text: str) -> float:
    """Parse "52333.33", "45.000" or "45,5" and a trailing "k"."""
    thousands = 1000.0 if text.endswith("k") else 1.0
    text = text.rstrip("k")
    if re.fullmatch(r"\d{1,3}([.,]\d{3})+", text):
        # Spanish or English thousands separators: 45.000 / 45,000
        return float(re.sub(r"[.,]", "", text)) * thousands
    return float(text.replace(",", ".")) * thousands


_AMOUNT = re.compile(r"\d+(?:[.,]\d+)*k?")


def parse_salary(text: str | None) -> tuple[float | None, float | None]:
    """Parse a salary text into a gross yearly range in euros.

    Handles "de 40000 a 45000 €/año", "30000 €/año", "de 5000 a 5500 €/mensuales" (x12) and
    thousands written as "45.000" or "45k". Daily or hourly amounts and other currencies give
    ``None``: converting them to a year would be a guess.

    Args:
        text: Salary as written in the ad.

    Returns:
        Minimum and maximum yearly salary, or ``(None, None)``.
    """
    if not text or pd.isna(text):
        return None, None
    value = normalize_text(str(text)).replace(" ", "")
    if "€" not in value and "eur" not in value:
        return None, None
    if re.search(r"ano|anual|year|annual", value):
        factor = 1.0
    elif re.search(r"mes|mensual|month", value):
        factor = 12.0
    else:
        return None, None
    amounts = [_to_number(a) * factor for a in _AMOUNT.findall(value)]
    amounts = [a for a in amounts if SALARY_RANGE[0] <= a <= SALARY_RANGE[1]]
    if not amounts:
        return None, None
    return min(amounts), max(amounts)


def band(value: float | None, bands: tuple[tuple[str, float], ...]) -> str:
    """Put a number in its band.

    Args:
        value: Number to classify; ``None`` or NaN gives ``NOT_STATED``.
        bands: Labels with their (inclusive) upper bounds, in increasing order.

    Returns:
        The band label.
    """
    if value is None or pd.isna(value):
        return NOT_STATED
    for label, upper in bands:
        if value <= upper if bands is EXPERIENCE_BANDS else value < upper:
            return label
    return bands[-1][0]


# %% TABLE


def enrich(ads: pd.DataFrame) -> pd.DataFrame:
    """Add the derived columns to a table of ads.

    Args:
        ads: Table with ``title``, ``snippet`` and ``salary`` columns.

    Returns:
        A copy with ``role``, ``seniority``, ``work_mode``, ``skills`` (list),
        ``experience_years``, ``experience_band``, ``salary_min``, ``salary_max``,
        ``salary_annual`` (middle of the range), ``salary_band`` and ``is_data_scientist``.
    """
    out = ads.copy()
    titles = out["title"].fillna("").astype(str).map(normalize_text)
    snippets = out["snippet"].fillna("").astype(str).map(normalize_text)
    texts = titles + " " + snippets
    # The role comes from the title only: the snippet often names other roles
    out["role"] = titles.map(lambda t: first_match(ROLES, t)).replace(NOT_STATED, OTHER_ROLE)
    seniority = titles.map(lambda t: first_match(SENIORITIES, t))
    out["seniority"] = seniority.where(seniority != NOT_STATED, snippets.map(snippet_seniority))
    out["work_mode"] = texts.map(lambda t: first_match(WORK_MODES, t))
    out["skills"] = texts.map(find_skills)
    out["experience_years"] = texts.map(experience_years)
    out["experience_band"] = out["experience_years"].map(lambda v: band(v, EXPERIENCE_BANDS))
    salaries = out["salary"].map(parse_salary) if "salary" in out else pd.Series(dtype=object)
    out["salary_min"] = [low for low, _ in salaries]
    out["salary_max"] = [high for _, high in salaries]
    out["salary_annual"] = (out["salary_min"] + out["salary_max"]) / 2
    out["salary_band"] = out["salary_annual"].map(lambda v: band(v, SALARY_BANDS))
    out["is_data_scientist"] = out["role"] == "data scientist"
    return out
