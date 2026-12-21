import pandas as pd
import pytest

from job_vacancies import enrichment as e
from job_vacancies import skills as skill_dictionary


@pytest.mark.parametrize(
    ("title", "role", "seniority"),
    [
        ("Principal Data Scientist", "data scientist", "principal"),
        ("Lead Data Scientist", "data scientist", "lead"),
        ("Head of Data Science", "data scientist", "lead"),
        ("Científico/a de Datos Sénior", "data scientist", "senior"),
        ("Data Scientist Sr.", "data scientist", "senior"),
        ("Machine Learning Engineer", "ML/AI engineer", "sin dato"),
        ("Ingeniero/a Senior de Datos e IoT", "data engineer", "senior"),
        ("Data Pipeline Engineer | Python", "data engineer", "sin dato"),
        ("Junior Data Analyst", "data analyst", "junior"),
        ("Power BI Developer", "BI", "sin dato"),
        ("Senior Python Engineer", "otros", "senior"),
        ("Leading insurer seeks Data Scientist", "data scientist", "sin dato"),
    ],
)
def test_role_and_seniority(title: str, role: str, seniority: str) -> None:
    out = e.enrich(pd.DataFrame({"title": [title], "snippet": [""], "salary": [None]}))
    assert out["role"].iloc[0] == role
    assert out["seniority"].iloc[0] == seniority
    assert bool(out["is_data_scientist"].iloc[0]) is (role == "data scientist")


@pytest.mark.parametrize(
    ("text", "mode"),
    [
        ("Puesto en remoto", "remoto"),
        ("100% Remote", "remoto"),
        ("Teletrabajo total", "remoto"),
        ("Modelo híbrido con 2 días de teletrabajo", "híbrido"),
        ("Hybrid Work", "híbrido"),
        ("3 días en oficina", "híbrido"),
        ("Trabajo presencial en Madrid", "presencial"),
        ("Gran empresa del sector", "sin dato"),
    ],
)
def test_work_mode(text: str, mode: str) -> None:
    assert e.first_match(e.WORK_MODES, e.normalize_text(text)) == mode


@pytest.mark.parametrize(
    ("title", "is_ai"),
    [
        ("Especialista en IA y Datos para la Transición", True),
        ("COORDINADOR/A EXPERTO IA", True),
        ("Arquitecto/a IA", True),
        ("Lead Data & IA Architect", True),
        ("AI Solution Architect", True),
        ("Head of Data & AI", True),
        ("Data & AI Consultant (Databricks)", True),
        # The AI is what is sold, the tool, the pupil or the client of a cybersecurity job
        ("Data & AI Sales Specialist", False),
        ("Senior Marketer, AI Expert", False),
        ("AI Training Specialist", False),
        ("Cybersecurity Consultant - IA Specialist", False),
        ("Developer (AI-Native)", False),
        ("Arquitecto/a de Datos", False),
        ("Especialista en Gobernanza de Datos", False),
    ],
)
def test_jobs_about_ai(title: str, is_ai: bool) -> None:
    role = e.classify_role(e.normalize_text(title), "")
    assert (role == "ML/AI engineer") is is_ai


def test_the_title_and_the_snippet_do_not_make_a_phrase() -> None:
    ads = pd.DataFrame({"title": ["Data Team"], "snippet": ["Lead the change"], "salary": [None]})
    assert e.enrich(ads)["skills"].iloc[0] == []


def test_skills_are_unified() -> None:
    text = e.normalize_text(
        "Experiencia con IA generativa (LLMs, RAG), PySpark, Azure, PowerBI, inglés, R y SQL"
    )
    dictionary = skill_dictionary.load()
    skills = skill_dictionary.find(text, dictionary)
    for skill in (
        "IA generativa",
        "LLM",
        "RAG / búsqueda semántica",
        "spark",
        "azure",
        "power bi",
        "inglés",
        "r",
        "sql",
    ):
        assert skill in skills
    # AI and IA are the same generic skill; "R&D" is not the R language
    assert skill_dictionary.find("ai team", dictionary) == ["IA"]
    assert skill_dictionary.find("inteligencia artificial", dictionary) == ["IA"]
    assert "r" not in skill_dictionary.find("r&d department", dictionary)


@pytest.mark.parametrize(
    ("text", "years"),
    [("al menos 3 años de experiencia", 3), ("2-4 years", 2), ("5+ años", 5), ("Python 3", None)],
)
def test_experience(text: str, years: float | None) -> None:
    assert e.experience_years(e.normalize_text(text)) == years


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("de 40000 a 45000 €/año", (40000, 45000)),
        ("30000 €/año", (30000, 30000)),
        ("de 5000 a 5500 €/mensuales", (60000, 66000)),
        ("45.000 - 55.000 € brutos/año", (45000, 55000)),
        ("40k-50k €/año", (40000, 50000)),
        ("35 €/día", (None, None)),
        ("$1,000 per month", (None, None)),
        (None, (None, None)),
    ],
)
def test_parse_salary(text: str | None, expected: tuple[float | None, float | None]) -> None:
    assert e.parse_salary(text) == expected


def test_bands() -> None:
    assert e.band(29_999, e.SALARY_BANDS) == "<30k"
    assert e.band(30_000, e.SALARY_BANDS) == "30-40k"
    assert e.band(95_000, e.SALARY_BANDS) == ">80k"
    assert e.band(None, e.SALARY_BANDS) == e.NOT_STATED
    assert e.band(2, e.EXPERIENCE_BANDS) == "0-2 años"
    assert e.band(3, e.EXPERIENCE_BANDS) == "3-5 años"


def test_enrich_salary_columns() -> None:
    out = e.enrich(
        pd.DataFrame(
            {
                "title": ["Data Scientist"],
                "snippet": ["remote"],
                "salary": ["de 40000 a 50000 €/año"],
            }
        )
    )
    row = out.iloc[0]
    assert row["salary_annual"] == 45000
    assert row["salary_band"] == "40-50k"
    assert row["work_mode"] == "remoto"


@pytest.mark.parametrize(
    ("title", "snippet", "level"),
    [
        ("Data Engineer", "Buscamos un/a Data Engineer Senior con experiencia", "senior"),
        ("Data Engineer", "incorporar un/a senior data engineer", "senior"),
        ("Data Engineer", "seeking a mid-level big data developer", "medio"),
        ("Data Engineer", "busqueda de un junior data engineer", "junior"),
        ("Data Engineer", "perfil semi senior data", "medio"),
        ("Data Engineer", "communicating results to senior management", "sin dato"),
        ("Data Engineer", "you will lead the data team; funciones principales", "sin dato"),
        ("Data Engineer", "todos los puestos de junior data scientist", "sin dato"),
        ("Data Engineer", "senior data engineer o junior data engineer", "sin dato"),
        ("Lead Data Engineer", "apoyo a un junior data engineer", "lead"),
        ("Data Scientist Semi Senior", "", "medio"),
    ],
)
def test_seniority_falls_back_to_snippet(title: str, snippet: str, level: str) -> None:
    ads = pd.DataFrame({"title": [title], "snippet": [snippet], "salary": [None]})
    assert e.enrich(ads)["seniority"].iloc[0] == level


@pytest.mark.parametrize(
    ("title", "role"),
    [
        ("Analista de Datos", "data analyst"),
        ("Data & Application Analyst - Madrid", "data analyst"),
        ("Analista Sénior de Datos y Sistemas", "data analyst"),
        ("Strategic Insights Analyst", "data analyst"),
        ("Analista Programador/a Java", "otros"),
        ("Analista-Programador Bases de datos Oracle", "otros"),
        ("Analista Funcional de Aplicaciones", "otros"),
        ("Analistas de sistemas, nivel superior", "otros"),
        ("Finance Systems Analyst", "otros"),
        ("Financial Reporting Analyst B-LINK", "otros"),
        ("Consolidation and Reporting Senior Analyst", "otros"),
        ("Data Analyst - Regulatory Reporting", "data analyst"),
    ],
)
def test_data_analyst_leaves_out_other_analysts(title: str, role: str) -> None:
    ads = pd.DataFrame({"title": [title], "snippet": [""], "salary": [None]})
    assert e.enrich(ads)["role"].iloc[0] == role


@pytest.mark.parametrize(
    ("title", "snippet", "role"),
    [
        ("Agile Delivery Leader - Data & Analytics", "", "gestión de proyectos"),
        (
            "Enterprise AI & Data Lead",
            "ACME is seeking a Portfolio Manager",
            "gestión de proyectos",
        ),
        ("AI Platform Product Owner", "", "gestión de proyectos"),
        ("Data & Analytics Business Analyst", "", "business analyst"),
        ("Energy Optimization Analyst", "ACME seeks a Business Analyst", "business analyst"),
        ("Predictive Analytics & Systems Engineer", "", "otros"),
        ("AI & Analytics Lead", "", "otros"),
        ("AI & Analytics Lead", "An experienced data analyst is sought", "data analyst"),
        ("Data Analytics Internship", "", "data analyst"),
        ("Deal Desk Analyst", "", "otros"),
        ("Data Analyst / Power BI Developer", "", "data analyst"),
        ("Analista de Datos | Oracle Analytics Cloud", "", "data analyst"),
        ("Power BI Developer", "", "BI"),
        ("Analista Técnico (Oracle Analytics Cloud)", "", "BI"),
        ("Data Scientist", "You will work with the product owner", "data scientist"),
    ],
)
def test_team_names_do_not_decide_the_role(title: str, snippet: str, role: str) -> None:
    ads = pd.DataFrame({"title": [title], "snippet": [snippet], "salary": [None]})
    assert e.enrich(ads)["role"].iloc[0] == role


@pytest.mark.parametrize(
    ("title", "role"),
    [
        ("Analista SOC N2", "ciberseguridad"),
        ("Consultor/a GRC", "ciberseguridad"),
        ("Senior Security Architect", "ciberseguridad"),
        ("Cybersecurity Analyst", "ciberseguridad"),
        ("Ingeniero/a de Seguridad IAM", "ciberseguridad"),
        ("Tech_Security Manager", "ciberseguridad"),
        ("Microsoft Purview Security & Data Protection Engineer", "ciberseguridad"),
        ("Técnico/a ciberdefensa activa", "ciberseguridad"),
        ("Senior Data Scientist - Cyber Risk Analytics", "data scientist"),
        ("Data Engineer para ciberdefensa", "data engineer"),
        ("Project Manager - Ciberseguridad", "gestión de proyectos"),
        ("Java Backend Engineer (Cyber Defense)", "otros"),
        ("Cybersecurity Sales Engineer", "otros"),
        ("Vigilante de Seguridad", "otros"),
        ("Técnico PRL - Seguridad y Salud", "otros"),
        ("Ingeniero/a de seguridad industrial", "otros"),
        ("Ingeniero/a Hardware digital, FPGA y SoC", "otros"),
        ("Space Security Engineer", "otros"),
    ],
)
def test_cybersecurity_role(title: str, role: str) -> None:
    ads = pd.DataFrame({"title": [title], "snippet": [""], "salary": [None]})
    assert e.enrich(ads)["role"].iloc[0] == role


@pytest.mark.parametrize(
    ("title", "snippet", "both"),
    [
        ("Senior Data Scientist: Cyber Risk Analytics", "", True),
        ("AI Security Engineer", "", True),
        ("Data Engineer para ciberdefensa", "", True),
        ("Senior MLOps Engineer", "join our threat management team in the CISO domain", True),
        ("Penetration Tester", "tests of machine learning systems", True),
        ("Data Scientist", "", False),
        ("Pentester", "", False),
        # The services of the company, not the job
        ("Data Scientist", "soluciones de cloud, ciberseguridad, big data e IA", False),
        ("Pentester", "soluciones de cloud, ciberseguridad, big data e IA", False),
        ("Security Compliance Specialist: AI Evaluation", "", False),
        ("Driver", "machine learning and malware", False),
    ],
)
def test_jobs_that_join_cybersecurity_and_data(title: str, snippet: str, both: bool) -> None:
    ads = pd.DataFrame({"title": [title], "snippet": [snippet], "salary": [None]})
    assert e.enrich(ads)["cyber_data"].iloc[0] == both


@pytest.mark.parametrize(
    ("title", "snippet", "kind"),
    [
        ("AI Technical Lead", "Convertir LLMs, agentes y RAG en productos", e.AI_GENERATIVE),
        ("AI Architect", "Agent-based architectures for the company", e.AI_GENERATIVE),
        ("Senior Data Scientist", "Advanced risk and pricing models", e.AI_CLASSIC),
        ("MLOps Engineer", "Docker y Kubernetes", e.AI_CLASSIC),
        # Vertex AI is a platform for any kind of model
        ("Data Scientist", "Machine learning en Vertex AI", e.AI_CLASSIC),
        ("Senior AI Architect", "Designing MLOps and LLMOps strategies", e.AI_HYBRID),
        ("Data Scientist", "Machine learning e IA generativa", e.AI_HYBRID),
        ("Lead Data & IA Architect", "Conectar la técnica con el negocio", e.AI_UNCLEAR),
        ("Data Scientist", "Buscamos talento", e.AI_UNCLEAR),
        ("Data Analyst", "SQL y Power BI", ""),
    ],
)
def test_kind_of_ai(title: str, snippet: str, kind: str) -> None:
    ads = pd.DataFrame({"title": [title], "snippet": [snippet], "salary": [None]})
    assert e.enrich(ads)["ai_kind"].iloc[0] == kind
    assert kind in {"", *(name for name, _ in e.AI_KINDS)}
