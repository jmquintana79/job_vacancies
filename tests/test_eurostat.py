from typing import Any

import pytest

from job_vacancies.sources import eurostat

# Two dimensions (2 x 2); the value at position 2 is missing on purpose
JSONSTAT: dict[str, Any] = {
    "id": ["indic_em", "time"],
    "size": [2, 2],
    "dimension": {
        "indic_em": {"category": {"index": {"JOBVAC": 0, "JVR": 1}}},
        "time": {"category": {"index": {"2025-Q4": 1, "2025-Q3": 0}}},
    },
    "value": {"0": 20499, "1": 20327, "3": 0.9},
}


def test_parse_jsonstat() -> None:
    df = eurostat.parse_jsonstat(JSONSTAT)
    assert df.to_dict("records") == [
        {"indic_em": "JOBVAC", "time": "2025-Q3", "value": 20499},
        {"indic_em": "JOBVAC", "time": "2025-Q4", "value": 20327},
        {"indic_em": "JVR", "time": "2025-Q4", "value": 0.9},
    ]


@pytest.mark.slow
def test_download_spain() -> None:
    df = eurostat.download("ES")
    assert set(df["geo"]) == {"ES"}
    assert "JOBVAC" in set(df["indic_em"])
