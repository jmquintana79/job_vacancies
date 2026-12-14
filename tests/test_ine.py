from typing import Any

import pytest

from job_vacancies.sources import ine

TAIL = "Puestos de trabajo vacantes en un CCC. Total. "


def _series(name: str, points: list[tuple[int, int, float | None]]) -> dict[str, Any]:
    return {
        "Nombre": name,
        "Data": [
            {"Anyo": year, "FK_Periodo": period, "Valor": value, "Secreto": False}
            for year, period, value in points
        ],
    }


def test_parse_regions() -> None:
    series = [
        _series(
            f"Madrid, Comunidad de. Industria, construcción y servicios (excepto). {TAIL}",
            [(2026, 20, 27404.0), (2026, 19, 30672.0), (2025, 22, None)],
        )
    ]
    df = ine.parse_table(series, "region")
    assert df["region"].unique().tolist() == ["Madrid, Comunidad de"]
    assert df["quarter"].tolist() == [1, 2]
    assert str(df["date"].iloc[-1].date()) == "2026-04-01"
    assert df["vacancies"].tolist() == [30672.0, 27404.0]


def test_parse_sectors() -> None:
    series = [_series(f"Total Nacional. Información y comunicaciones. {TAIL}", [(2026, 20, 1.0)])]
    df = ine.parse_table(series, "sector")
    assert df["sector"].tolist() == ["Información y comunicaciones"]


@pytest.mark.slow
def test_download_regions() -> None:
    df = ine.download(6064)
    assert "Madrid, Comunidad de" in set(df["region"])
    assert df["date"].min().year == 2013
