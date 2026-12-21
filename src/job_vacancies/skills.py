"""Dictionary of skills, kept in ``reference/skills.csv`` so that the user can extend it.

Each row is a skill, its synonyms in plain text (see ``text.synonym_pattern``) and its family.
The name of the skill is always one of its synonyms. The skills are looked up when the ads are
analysed, so a new one also applies to the ads already saved.
"""

import logging
import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from job_vacancies.config import REFERENCE_DIR
from job_vacancies.text import normalize_text, synonyms_regex

logger = logging.getLogger(__name__)

SKILLS_FILE = REFERENCE_DIR / "skills.csv"
COLUMNS = ["skill", "synonyms", "family"]
SEP = " | "

GEN_AI = "IA generativa"
MANAGEMENT = "Gestión y estrategia"

# "Dominio" is what the job is about (cybersecurity, pricing) and MANAGEMENT, what is asked to who
# leads or deals with the business; the rest are tools and techniques
FAMILIES = (
    "Lenguajes",
    "ML / IA",
    GEN_AI,
    "Ingeniería de datos",
    "Cloud",
    "BI",
    "MLOps",
    "Ciberseguridad",
    "Idiomas",
    "Dominio",
    MANAGEMENT,
)


@dataclass(frozen=True)
class Skill:
    """A skill of the dictionary.

    Attributes:
        name: Canonical name stored in the data and shown in the dashboard.
        synonyms: Other ways to write it, in plain text.
        family: Group of the skill.
        regex: Compiled name and synonyms, for normalized text.
    """

    name: str
    synonyms: tuple[str, ...]
    family: str
    regex: re.Pattern[str]


def _split(synonyms: str) -> list[str]:
    return [part.strip() for part in synonyms.split("|") if part.strip()]


def load(path: Path | None = None) -> list[Skill]:
    """Read the dictionary, in the order of the file.

    Args:
        path: Skills CSV (default: ``reference/skills.csv``).

    Returns:
        The skills. Rows without a usable name are skipped with a warning.
    """
    path = path or SKILLS_FILE
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = set(COLUMNS) - set(table.columns)
    if missing:
        raise ValueError(f"{path} needs the columns {', '.join(COLUMNS)}")
    skills = []
    for row in table.to_dict("records"):
        name = str(row["skill"]).strip()
        synonyms = _split(str(row["synonyms"]))
        regex = synonyms_regex([name, *synonyms])
        if not name or regex is None:
            logger.warning("Skipped a row of %s without a valid skill: %s", path.name, row)
            continue
        skills.append(Skill(name, tuple(synonyms), str(row["family"]).strip(), regex))
    return skills


def save(skills: Iterable[Skill], path: Path | None = None) -> Path:
    """Write the dictionary sorted by family and name.

    Args:
        skills: Skills to write.
        path: Skills CSV (default: ``reference/skills.csv``).

    Returns:
        The path written.
    """
    path = path or SKILLS_FILE
    families = {family: i for i, family in enumerate(FAMILIES)}
    ordered = sorted(
        skills,
        key=lambda s: (families.get(s.family, len(families)), s.family, normalize_text(s.name)),
    )
    rows = [[s.name, SEP.join(s.synonyms), s.family] for s in ordered]
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=COLUMNS).to_csv(path, index=False)
    return path


def by_family(families: Iterable[str], path: Path | None = None) -> frozenset[str]:
    """Names of the skills of some families.

    Args:
        families: Names of the families.
        path: Skills CSV (default: ``reference/skills.csv``).

    Returns:
        The skill names.
    """
    wanted = set(families)
    return frozenset(skill.name for skill in load(path) if skill.family in wanted)


def find(text: str, skills: Iterable[Skill]) -> list[str]:
    """Names of the skills mentioned in a text, in dictionary order.

    Args:
        text: Normalized text (see ``text.normalize_text``).
        skills: Dictionary (see ``load``).

    Returns:
        The skill names.
    """
    return [skill.name for skill in skills if skill.regex.search(text)]


def add(
    name: str,
    family: str,
    synonyms: Iterable[str] = (),
    force: bool = False,
    path: Path | None = None,
) -> tuple[Skill, bool]:
    """Add a skill, or new synonyms to one that already exists.

    Args:
        name: Skill name.
        family: One of ``FAMILIES`` or a family already in the file (case and accents do not
            matter).
        synonyms: Other ways to write it.
        force: Add it even if another skill already finds that name.
        path: Skills CSV (default: ``reference/skills.csv``).

    Returns:
        The skill as saved and whether the file changed.

    Raises:
        ValueError: If the name or a synonym is not valid, the family is unknown, or the name is
            already found by another skill and ``force`` is not set.
    """
    name = " ".join(name.split())
    new = [" ".join(s.split()) for s in synonyms if s.strip()]
    for text in (name, *new):
        if "|" in text or synonyms_regex([text]) is None:
            raise ValueError(f"Not a valid skill or synonym: {text!r}")
    skills = load(path)
    known = {normalize_text(f): f for f in (*FAMILIES, *(s.family for s in skills)) if f}
    canonical = known.get(normalize_text(family.strip()))
    if canonical is None:
        raise ValueError(f"Unknown family {family!r}. Use one of: {', '.join(known.values())}")

    key = normalize_text(name)
    current = next((s for s in skills if normalize_text(s.name) == key), None)
    if current is None:
        owners = find(key, skills)
        if owners and not force:
            raise ValueError(
                f"{name!r} is already found by the skill {', '.join(owners)}. "
                "Use --force to add it anyway as a separate skill"
            )
        kept: list[str] = []
    else:
        name, kept = current.name, list(current.synonyms)
        if current.family != canonical:
            logger.warning("%s stays in the family %s", name, current.family)
            canonical = current.family
    seen = {normalize_text(s) for s in (name, *kept)}
    for synonym in new:
        if normalize_text(synonym) not in seen:
            seen.add(normalize_text(synonym))
            kept.append(synonym)
    if current is not None and len(kept) == len(current.synonyms):
        return current, False
    regex = synonyms_regex([name, *kept])
    assert regex is not None  # the name was checked above
    skill = Skill(name, tuple(kept), canonical, regex)
    save([s for s in skills if s is not current] + [skill], path)
    return skill, True


# %% SUGGESTIONS

# Words that cannot start or end a suggestion: grammar and the usual wording of any ad
_STOPWORDS = frozenset(
    """
    a al algo ante antes asi aun bajo cada como con contra cual cuando cuya cuyo da dar de del
    desde donde dos durante e el ella en entre era es esa ese eso esta estamos estan estar estas
    este esto estos fue ha hacia han has hasta hay hemos incluso ir la las le les lo los mas me
    mediante mi mientras mismo muy nada ni no nos nuestra nuestras nuestro nuestros nueva nuevas
    nuevo nuevos o os otra otras otro otros para pero poder por porque puede pueden que quien se
    sea segun ser seras si sido siempre sin sobre solo somos son su sus tal tambien tanto te
    tener tendras ti tiene tienes toda todas todo todos traves tu tus un una unas uno unos via y
    ya
    about across after all also an and any are as at be been both but by can could do each every
    for from get has have he help helping her here his how i if in into is it its join just like
    ll make more most must my new next no not now of off on one or other our out over own per
    re s she should so some such t than that the their them then there these they this those
    through to under up us use used using ve via was we well what when where which while who will
    with within without work would you your
    actualmente alto altamente amplia anos aportar apoyo area areas beneficios busca buscamos
    buscando buscar candidato capacidad cliente clientes colaborar compania companias
    conocimientos contrato crecimiento crecer definir desarrollar desarrollo dia dias disenar
    diseno diferentes distintos empresa empresas encargado entorno entornos equipo equipos
    espana evolucion experiencia formar formacion funciones garantizar global gran grande grandes
    grupo horario implementar importante incorporar incorporarse incorporacion indefinido
    informacion jornada laboral larga lider madrid mantener mantenimiento mejora mejorar mision
    modalidad multinacional necesidades nivel objetivo ofrecemos oportunidad parte participar
    participara participaras perfil persona personas plan posicion principales profesional
    profesionales proyecto proyectos puesto realizar requisitos responsabilidades responsable
    rol sector seguimos seleccion seleccionada servicios solidos solida solucion soluciones
    tareas tecnologia tecnologias tecnologica tecnologico tipo trabajar trabajando trabajo
    unirse unete vacante valor varios
    ability analyst best build building business candidate career client clients collaborate
    collaboration company competitive contribute create culture date day deliver delivering
    delivery description design develop developer developing development drive driven dynamic
    engineer engineers ensure ensuring environment exciting experience experienced expert
    flexible focus full fully future group growing growth high highly home hours hybrid id ideal
    impact implement improve innovative interested international job key large lead leading
    looking location maintain maintaining manage member mission multiple offer opportunity
    optimize part passionate people play posted quality real remote required requirements
    requisition responsibilities responsible role scalable seeking senior skills solution
    solutions spain strong successful support supporting team teams time today tools
    understanding value various way wide working world year years
    analista analistas apply bi cientifico data datos desarrollador hibrido hybrid ingeniero
    ingeniera junior programador remoto scientist scientists specialist consultor consultora
    teletrabajo
    across active actividades activo adaptar alcance analisis analytics analizar analytical
    application aplicaciones approach architect architects arquitecto asegurar available based
    basadas benefits better big both calidad cambio capabilities carrera center central centre
    clave close colaboraras combina complex complejos completa completo comunicacion conocimiento
    consultant consultants consultoria continua continuo core corporate create creacion crear
    critical crucial decision decisiones dedicada dedicado dentro desarrollaras desarrolla
    developers digital direct directamente disenara donde driving efficient efficiency eficiencia
    empleo enable encargara end engineering enterprise equipment especialista especializada
    especializado estable estrategica estrategico estrategicas estrategicos european excelente
    experto expertise external final financiero financial formaras foco gestion gestionar
    hands-on head herramientas hiring impacto impulsar ingenieria iniciativas innovacion
    innovadora innovadores innovation insights integracion integrar inteligencia intelligence
    internacional internacionales internal junto knowledge leader learn level liderar
    local main making management manager market mas menos mejor mejores mercado minimo modelo
    modelos models modern mundo necesitamos need needs negocio nacional offers office on-site
    operations operaciones opportunities optimizacion optimizar organization parte passion
    people perfect pipelines plataforma plataformas platform platforms position power practices
    proceso procesos process processes product products productos professional programa
    programadora programas project projects provide puesta publico real-time reporting
    responsibility results science scale seeks senior sera serving servicio services shape
    share sistema sistemas software soporte stack stakeholders start state strategic strategy
    system systems talent talento technical technologies technology tecnica tecnicas tecnico
    tecnicos temporal term titulacion together toma trabajaras transform transformacion
    transformation transforming trusted turn unica unit unique users valorara valoramos
    vida work-life write
    """.split()
)


def suggest(
    ads: pd.DataFrame,
    skills: list[Skill],
    min_ads: int = 4,
    min_companies: int = 3,
) -> pd.DataFrame:
    """Frequent words and phrases of the ads that no skill covers yet.

    Only a help to find candidates: most of them are not skills, so the user picks. Phrases of
    a single company are left out (they come from its template), and so are company names.

    Args:
        ads: Ads with ``title``, ``snippet`` and ``company``.
        skills: Current dictionary.
        min_ads: Minimum number of ads with the phrase.
        min_companies: Minimum number of companies with the phrase.

    Returns:
        Columns ``phrase``, ``ads``, ``companies`` and ``example`` (a title): first the phrases
        of several words (more often a skill than a single word), most companies first.
    """
    found: dict[str, set[int]] = defaultdict(set)
    titles = ads["title"].fillna("").astype(str).tolist()
    snippets = ads["snippet"].fillna("").astype(str).tolist()
    companies = ads["company"].fillna("").astype(str).map(normalize_text).tolist()
    for i, (title, snippet) in enumerate(zip(titles, snippets, strict=True)):
        text = normalize_text(f"{title} | {snippet}")
        # Cut out the known skills, or their pieces ("power" of Power BI) would be suggested
        for skill in skills:
            text = skill.regex.sub(" | ", text)
        text = re.sub(r"/(as?|es|o)\b", "", text)  # "ingeniero/a"
        # Phrases do not cross punctuation; "ci/cd" and "s/4hana" are one word
        for part in re.split(r"[^\w\s/+#&-]|\s[-–|/&]+\s", text):
            words = re.findall(r"[a-z][\w+#]*(?:[/&-]\w+)*", part)
            for size in (1, 2, 3):
                for start in range(len(words) - size + 1):
                    gram = words[start : start + size]
                    # "data" says nothing alone or at the end, but "data governance" does
                    starts_badly = gram[0] in _STOPWORDS and gram[0] != "data"
                    if starts_badly or gram[-1] in _STOPWORDS or len(gram[0]) < 2:
                        continue
                    found[" ".join(gram)].add(i)

    names = set(companies)
    rows = []
    for phrase, where in found.items():
        publishers = {companies[i] for i in where if companies[i]}
        if len(where) < min_ads or len(publishers) < min_companies:
            continue
        if any(phrase == name or name.startswith(phrase + " ") for name in names):
            continue
        rows.append((phrase, len(where), len(publishers), titles[min(where)], where))
    # "supply chain" says more than "chain": drop a phrase if a longer one has nearly its ads
    kept = [
        row[:4]
        for row in rows
        if not any(
            len(other[0]) > len(row[0])
            and f" {row[0]} " in f" {other[0]} "
            and len(other[4]) >= 0.8 * len(row[4])
            for other in rows
        )
    ]
    kept.sort(key=lambda row: (" " not in row[0], -row[2], -row[1], row[0]))
    return pd.DataFrame(kept, columns=["phrase", "ads", "companies", "example"])
