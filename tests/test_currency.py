from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from job_vacancies import currency, enrichment
from job_vacancies.sources import ecb

RATES_CSV = """KEY,FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE
EXR.D.GBP.EUR.SP00.A,D,GBP,EUR,SP00,A,2026-12-11,0.8
EXR.D.GBP.EUR.SP00.A,D,GBP,EUR,SP00,A,2026-12-14,0.9
EXR.D.USD.EUR.SP00.A,D,USD,EUR,SP00,A,2026-12-11,1.25
"""


@pytest.mark.parametrize(
    ("salary", "code"),
    [
        ("93200 £/año", "GBP"),
        ("de 3000 a 3500 $/mensuales", "USD"),
        ("80000 CHF", "CHF"),
        ("40000 €/año", None),
        ("50000 EUR", None),
        ("40000 € (43000 $)", None),
        ("30000", None),
        (None, None),
        (float("nan"), None),
    ],
)
def test_foreign_currency(salary: object, code: str | None) -> None:
    assert currency.foreign_currency(salary) == code


@pytest.mark.parametrize(
    ("salary", "text"),
    [
        ("93600 £/año", "≈ 117.000 €/año"),
        ("de 79000 a 98000 £/año", "≈ 98.800-122.000 €/año"),
        ("700 £/semanales", "≈ 875 €/semanales"),
        ("£90,000", "≈ 112.000 €"),
        ("£ a convenir", None),
    ],
)
def test_to_euros(salary: str, text: str | None) -> None:
    assert currency.to_euros(salary, 0.8) == text


def _ads() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "id": ["1", "2", "3", "4"],
            "title": ["Data Scientist"] * 4,
            "snippet": [""] * 4,
            "salary": ["80000 £/año", "50000 €/año", "100000 $/año", None],
            # A Sunday: the rate is the one of Friday
            "updated": pd.to_datetime(["2026-12-13", "2026-12-13", None, "2026-12-13"]),
            "date": pd.to_datetime(["2026-12-14"] * 4),
        }
    )


def test_rates_are_saved_once_per_ad(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[list[str], date, date]] = []

    def download(currencies: list[str], start: date, end: date) -> pd.DataFrame:
        calls.append((currencies, start, end))
        return ecb.parse(RATES_CSV)

    monkeypatch.setattr(ecb, "download", download)
    assert ecb.update(_ads(), tmp_path) is not None
    assert calls == [(["GBP", "USD"], date(2026, 12, 3), date(2026, 12, 14))]
    rates = ecb.load(tmp_path).set_index("id")
    assert rates["rate"].to_dict() == {"1": 0.8, "3": 1.25}
    assert rates.loc["1", "rate_date"] == pd.Timestamp("2026-12-11")
    # Every ad has its rate: no more requests
    assert ecb.update(_ads(), tmp_path) is None
    assert len(calls) == 1

    ads = currency.add_euros(_ads(), ecb.load(tmp_path))
    assert ads["salary_eur"].tolist()[:3] == ["≈ 100.000 €/año", None, "≈ 80.000 €/año"]
    # Shown, but out of the salary statistics
    assert enrichment.enrich(ads)["salary_annual"].notna().tolist() == [False, True, False, False]


def test_without_rates(tmp_path: Path) -> None:
    assert currency.add_euros(_ads(), ecb.load(tmp_path))["salary_eur"].isna().all()
