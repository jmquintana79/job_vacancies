from datetime import date, datetime
from pathlib import Path

from job_vacancies import freshness
from job_vacancies.freshness import SourceState


def test_state_round_trip(tmp_path: Path) -> None:
    assert freshness.load_state(tmp_path) == SourceState()
    state = SourceState(datetime(2026, 12, 14, 10), date(2026, 4, 1))
    freshness.save_state(tmp_path, state)
    assert freshness.load_state(tmp_path) == state


def test_next_release_quarterly() -> None:
    # Data until 2026-Q2: Q3 ends on 30 September, plus the publication lag
    expected = freshness.next_release(date(2026, 4, 1), "quarterly")
    assert expected == date(2026, 9, 30) + (expected - date(2026, 9, 30))
    assert (expected - date(2026, 9, 30)).days == freshness.QUARTER_LAG_DAYS


def test_is_due() -> None:
    # No data: always due
    assert freshness.is_due(SourceState(), "quarterly", date(2026, 12, 14))[0]
    # Quarterly, next quarter not published yet
    state = SourceState(datetime(2026, 9, 1), date(2026, 4, 1))
    due, reason = freshness.is_due(state, "quarterly", date(2026, 11, 1))
    assert not due and "not expected before" in reason
    # Due date passed, not checked recently
    assert freshness.is_due(state, "quarterly", date(2026, 12, 14))[0]
    # Due date passed but checked 2 days ago: wait for the recheck
    state.checked_at = datetime(2026, 12, 12)
    due, reason = freshness.is_due(state, "quarterly", date(2026, 12, 14))
    assert not due and "next check" in reason
    # Weekly source checked 8 days ago
    weekly = SourceState(datetime(2026, 12, 6), date(2026, 12, 4))
    assert freshness.is_due(weekly, "weekly", date(2026, 12, 14))[0]
