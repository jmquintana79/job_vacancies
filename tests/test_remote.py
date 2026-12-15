import pandas as pd
import pytest

from job_vacancies.remote import MADRID, REMOTE, REMOTE_UNSURE, REMOTE_VISITS, add_area, remote_area


@pytest.mark.parametrize(
    ("title", "snippet", "location", "area"),
    [
        ("Data Scientist", "La posición es 100% remoto desde España", "España", REMOTE),
        ("Senior Data Scientist (Remote)", "based in Spain. The role is fully remote", "España",
         REMOTE),
        ("Data Scientist", "Location: EU (Remote)", "España", REMOTE),
        ("Data Scientist", "Equipo de datos", "Teletrabajo", REMOTE),
        ("Data Scientist", "Remote from Portugal or Spain", "España", REMOTE),
        ("Data Scientist", "Híbrido o 100% remoto", "Málaga", REMOTE),
        ("Data Analyst Remoto", "5 días por semana, remoto", "Sevilla", REMOTE),
        # Doubtful: kept with their own label
        ("Analista", "El puesto es remoto, con asistencia puntual en Almussafes", "Valencia",
         REMOTE_VISITS),
        ("Data Scientist", "Remote, with occasional travel to the office", "España",
         REMOTE_VISITS),
        ("Data Scientist", "Remoto, un día al mes en la oficina", "Bilbao", REMOTE_VISITS),
        ("Data Analyst", "Medidas de flexibilidad (trabajo en remoto)", "Barcelona",
         REMOTE_UNSURE),
        ("Data Analyst", "we're open to remote candidates across Europe", "Cataluña", REMOTE),
        # Dropped
        ("Data Scientist", "with a 50% remote working model", "Barcelona", None),
        ("Staff Data Scientist", "across London, Barcelona or UK remote", "Barcelona", None),
        ("Data Scientist", "Remote (US only)", "España", None),
        ("Prácticas", "colaborar en remoto (hasta 2 días por semana)", "Barcelona", None),
        ("Data Analyst (Remote 2x/Week)", "", "Barcelona", None),
        ("Data Analyst", "3 días de teletrabajo", "Barcelona", None),
        ("Data Scientist", "Modelo híbrido con trabajo remoto", "Barcelona", None),
        ("Data Scientist", "En nuestra oficina", "Barcelona", None),
        # Madrid has its own search
        ("Data Scientist", "100% remoto", "Madrid", None),
    ],
)  # fmt: skip
def test_remote_area(title: str, snippet: str, location: str, area: str | None) -> None:
    assert remote_area(title, snippet, location) == area


def test_add_area() -> None:
    ads = pd.DataFrame(
        {
            "title": ["Data Scientist"] * 3,
            "snippet": ["En la oficina", "100% remoto", "UK remote"],
            "location": ["Madrid", pd.NA, "España"],
            "query_location": ["Comunidad de Madrid", "España", "España"],
        }
    )
    assert add_area(ads)["area"].tolist() == [MADRID, REMOTE]
    assert add_area(ads.drop(columns="query_location"))["area"].tolist() == [MADRID] * 3
