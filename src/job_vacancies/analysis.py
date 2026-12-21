"""Aggregations behind the dashboards: annual series, seasonality and growth rankings.

Every function takes the raw tables saved by ``job_vacancies.sources`` and returns a small
table ready to plot, so the dashboards only draw and the logic is tested here.
"""

from collections.abc import Collection, Sequence
from datetime import date

import pandas as pd

from job_vacancies.enrichment import CYBER_ROLE, NOT_STATED
from job_vacancies.text import normalize_text

# Eurostat NACE Rev. 2 sections, with the Spanish labels shown in the dashboards
NACE_LABELS: dict[str, str] = {
    "B-S": "Total (industria, construcción y servicios)",
    "C": "Industria manufacturera",
    "D": "Energía",
    "E": "Agua y residuos",
    "F": "Construcción",
    "G": "Comercio",
    "H": "Transporte y almacenamiento",
    "I": "Hostelería",
    "J": "Información y comunicaciones (TIC)",
    "K": "Finanzas y seguros",
    "L": "Inmobiliarias",
    "M": "Actividades profesionales, científicas y técnicas",
    "N": "Actividades administrativas",
    "O": "Administración pública",
    "P": "Educación",
    "Q": "Sanidad y servicios sociales",
    "R": "Actividades artísticas y recreativas",
    "S": "Otros servicios",
}

# Single sections only: the aggregates (B-E, G-N...) would count the same vacancies twice
NACE_SECTIONS: list[str] = [code for code in NACE_LABELS if "-" not in code]

# Sectors closest to the user's profile (health insurance, energy, data roles)
NACE_FOCUS: list[str] = ["J", "K", "M", "C", "Q"]

# Same focus in the INE section names (INE also publishes energy, which Eurostat hides for Spain)
INE_FOCUS: list[str] = [
    "Información y comunicaciones",
    "Actividades financieras y de seguros",
    "Actividades profesionales, científicas y técnicas",
    "Suministro de energía eléctrica, gas, vapor y aire acondicionado",
    "Industria manufacturera",
    "Actividades sanitarias y de servicios sociales",
]

INE_TOTAL = "Total Nacional"
INE_MADRID = "Madrid, Comunidad de"

MONTHS_ES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


# %% INDEED


def indeed_annual(df: pd.DataFrame, variable: str = "total postings") -> pd.DataFrame:
    """Annual mean of the seasonally adjusted Indeed index and its year-on-year change.

    Args:
        df: Table of ``sources.indeed.parse``.
        variable: ``"total postings"`` (every ad online) or ``"new postings"``.

    Returns:
        Columns ``year``, ``index`` (mean of the daily values), ``yoy`` (%), ``days`` and
        ``partial`` (the year is not complete yet).
    """
    series = df[df["variable"] == variable]
    annual = (
        series.groupby(series["date"].dt.year)
        .agg(index=("index_sa", "mean"), days=("index_sa", "size"))
        .rename_axis("year")
        .reset_index()
    )
    annual["yoy"] = annual["index"].pct_change() * 100
    # 2020 starts on 1 February and the current year is still running
    annual["partial"] = annual["days"] < 360
    return annual


def indeed_month_profile(df: pd.DataFrame, variable: str = "new postings") -> pd.DataFrame:
    """Seasonality of the ads: each month of the year against the mean of its year.

    Uses the index without seasonal adjustment (NSA), which keeps the seasonal pattern, and
    only complete years, so a missing month does not bias the mean.

    Args:
        df: Table of ``sources.indeed.parse``.
        variable: ``"new postings"`` (ads published, closest to hiring) or ``"total postings"``.

    Returns:
        Columns ``year``, ``month`` (1-12) and ``vs_year`` (% above or below the year's mean).
    """
    series = df[df["variable"] == variable].set_index("date")["index_nsa"]
    monthly = series.resample("MS").mean().to_frame("value")
    months = pd.DatetimeIndex(monthly.index)
    monthly["year"] = months.year
    monthly["month"] = months.month
    complete = monthly.groupby("year")["month"].transform("size") == 12
    monthly = monthly[complete]
    year_mean = monthly.groupby("year")["value"].transform("mean")
    monthly["vs_year"] = (monthly["value"] / year_mean - 1) * 100
    return monthly[["year", "month", "vs_year"]].reset_index(drop=True)


# %% QUARTERLY SERIES (EUROSTAT AND INE)


def eurostat_series(
    df: pd.DataFrame, indicator: str = "JOBVAC", adjusted: bool = False
) -> pd.DataFrame:
    """Select one indicator of ``jvs_q_nace2`` for every company size, by sector.

    Args:
        df: Table of ``sources.eurostat.download``.
        indicator: ``JOBVAC`` (vacancies), ``JOBOCC`` (occupied posts) or ``JVR`` (vacancy rate).
        adjusted: Seasonally adjusted values; the raw ones keep the seasonality.

    Returns:
        Columns ``date``, ``year``, ``quarter``, ``sector`` (NACE code) and ``value``.
    """
    rows = df[
        (df["indic_em"] == indicator)
        & (df["s_adj"] == ("SA" if adjusted else "NSA"))
        & (df["sizeclas"] == "TOTAL")
    ]
    out = rows.rename(columns={"nace_r2": "sector"})[["date", "sector", "value"]].copy()
    out["year"] = out["date"].dt.year
    out["quarter"] = out["date"].dt.quarter
    return out.sort_values(["sector", "date"]).reset_index(drop=True)


def annual_mean(df: pd.DataFrame, group: str, value: str) -> pd.DataFrame:
    """Annual mean of a quarterly series by group, keeping only complete years.

    Args:
        df: Quarterly table with columns ``year``, ``quarter``, ``group`` and ``value``.
        group: Column of the groups (sector, region...).
        value: Column of the values.

    Returns:
        Columns ``year``, ``group``, ``value`` (mean of the four quarters) and ``yoy`` (%).
    """
    counts = df.groupby([group, "year"])["quarter"].transform("nunique")
    complete = df[counts == 4]
    annual = complete.groupby([group, "year"])[value].mean().reset_index()
    annual["yoy"] = annual.groupby(group)[value].pct_change() * 100
    return annual


def quarter_profile(
    df: pd.DataFrame, group: str, value: str, since: int | None = None
) -> pd.DataFrame:
    """Seasonality by quarter: each quarter against the mean of its year, averaged over years.

    Args:
        df: Quarterly table (raw, not seasonally adjusted) with ``year``, ``quarter``,
            ``group`` and ``value``.
        group: Column of the groups (sector, region...).
        value: Column of the values.
        since: First year used; ``None`` for all.

    Returns:
        Columns ``group``, ``quarter`` (1-4) and ``vs_year`` (mean % above or below the year).
    """
    data = df if since is None else df[df["year"] >= since]
    counts = data.groupby([group, "year"])["quarter"].transform("nunique")
    data = data[counts == 4].copy()
    year_mean = data.groupby([group, "year"])[value].transform("mean")
    data["vs_year"] = (data[value] / year_mean - 1) * 100
    return data.groupby([group, "quarter"])["vs_year"].mean().reset_index()


def last_year_growth(df: pd.DataFrame, group: str, value: str) -> pd.DataFrame:
    """Change of the last four quarters against the four before, by group.

    Comparing sums of four quarters removes the seasonality without needing adjusted data.

    Args:
        df: Quarterly table with columns ``date``, ``group`` and ``value``.
        group: Column of the groups (sector, region...).
        value: Column of the values.

    Returns:
        Columns ``group``, ``last`` and ``previous`` (sums), ``growth`` (%), sorted by growth;
        the period covered is in the ``period`` attribute (``df.attrs``).
    """
    dates = sorted(df["date"].unique())[-8:]
    recent, before = dates[4:], dates[:4]
    last = df[df["date"].isin(recent)].groupby(group)[value].sum()
    previous = df[df["date"].isin(before)].groupby(group)[value].sum()
    out = pd.DataFrame({"last": last, "previous": previous}).dropna()
    out = out[out["previous"] > 0]
    out["growth"] = (out["last"] / out["previous"] - 1) * 100
    out = out.sort_values("growth").reset_index().rename(columns={"index": group})
    out.attrs["period"] = (pd.Timestamp(recent[0]), pd.Timestamp(recent[-1]))
    return out


def region_share(df: pd.DataFrame, region: str = INE_MADRID) -> pd.DataFrame:
    """Annual vacancies of a region and its share of the national total.

    Args:
        df: Table of ``sources.ine.download(6064)``.
        region: Region name as written by INE.

    Returns:
        Columns ``year``, ``region``, ``total`` (annual means of the quarters) and ``share`` (%).
    """
    annual = annual_mean(df, "region", "vacancies")
    pivot = annual.pivot(index="year", columns="region", values="vacancies")
    out = pd.DataFrame({"region": pivot[region], "total": pivot[INE_TOTAL]}).dropna()
    out["share"] = out["region"] / out["total"] * 100
    return out.reset_index()


# %% JOOBLE

# Minimum ads for a skill to appear in a cross table, and for a salary statistic to be shown
MIN_SKILL_ADS = 5
MIN_SALARY_ADS = 3

# Below this number of salaries a median still moves a lot with each new ad: shown, but marked
LOW_SAMPLE_ADS = 10

# Salary columns of an ad: both ends of the published range and its midpoint
SALARY_MEASURES: tuple[str, ...] = ("salary_min", "salary_annual", "salary_max")


def jooble_summary(ads: pd.DataFrame) -> dict[str, object]:
    """Headline figures of the saved and enriched Jooble ads (``enrichment.enrich``).

    Args:
        ads: Enriched table of the saved snapshots.

    Returns:
        Number of ads, of data scientist ads, of ads with a parsed salary, with a known work
        mode and with at least one skill, and the first and last snapshot dates.
    """
    return {
        "ads": len(ads),
        "data_scientist": int(ads["is_data_scientist"].sum()),
        "with_salary": int(ads["salary_annual"].notna().sum()),
        "with_mode": int((ads["work_mode"] != "sin dato").sum()),
        "with_skills": int((ads["skills"].str.len() > 0).sum()),
        "first": ads["date"].min(),
        "last": ads["date"].max(),
    }


def skills_by_group(
    ads: pd.DataFrame, group: str, groups: list[str] | None = None, min_ads: int = MIN_SKILL_ADS
) -> tuple[pd.DataFrame, pd.Series, int]:
    """Share of the ads of each group that mention each skill.

    Only ads with at least one skill count: an ad whose snippet names no technology says
    nothing about what it asks, and would only dilute the shares.

    Args:
        ads: Enriched ads.
        group: Column of the groups (``role``, ``seniority``...).
        groups: Groups to keep, in this order; ``None`` for all.
        min_ads: Skills mentioned by fewer ads (among those used) are left out.

    Returns:
        Table group x skill with the % of ads, the number of ads used per group, and the
        total number of ads used.
    """
    data = ads[ads["skills"].str.len() > 0]
    if groups is not None:
        data = data[data[group].isin(groups)]
    exploded = data[[group, "skills"]].explode("skills")
    counts = exploded["skills"].value_counts()
    keep = counts[counts >= min_ads].index
    per_group = data[group].value_counts()
    table = pd.crosstab(exploded[group], exploded["skills"])
    table = table.reindex(columns=[s for s in counts.index if s in keep], fill_value=0)
    if groups is not None:
        table = table.reindex([g for g in groups if g in per_group.index], fill_value=0)
    share = table.div(per_group.reindex(table.index), axis=0) * 100
    return share, per_group.reindex(share.index), len(data)


def with_management(ads: pd.DataFrame, management: Collection[str]) -> pd.Series:
    """Ads of jobs with a share of management.

    Args:
        ads: Enriched ads.
        management: Names of the skills of management.

    Returns:
        Mask of the ads that ask any of those skills or are of level lead (lead, head, manager...).
    """
    asked = ads["skills"].map(lambda names: any(name in management for name in names)).astype(bool)
    return asked | (ads["seniority"] == "lead")


def share_by_flag(
    values: pd.Series, flag: pd.Series, top: int | None = None
) -> tuple[pd.DataFrame, int, int]:
    """Share of the ads that have each value, in two groups of ads.

    Args:
        values: List of values of each ad; an empty list also counts in the total.
        flag: Mask of the ads of the first group, with the same index.
        top: Keep only the values in most ads.

    Returns:
        - One row per value, the most frequent first: ``yes`` and ``no`` (% of the ads of each
          group), and ``n_yes`` and ``n_no`` (number of ads).
        - Number of ads of the first group and of the second one.
    """
    sizes = int(flag.sum()), int((~flag).sum())
    # An ad counts once for each value, however many times it is in its list
    exploded = values.map(lambda names: list(dict.fromkeys(names))).explode().dropna()
    counts = exploded.value_counts()
    # Ties by name, so that the chart does not change between builds
    order = sorted(counts.index, key=lambda name: (-counts[name], str(name)))[:top]
    inside = exploded[flag.reindex(exploded.index)].value_counts()
    table = pd.DataFrame({"n_yes": inside.reindex(order, fill_value=0)}, index=order)
    table["n_no"] = counts.reindex(order) - table["n_yes"]
    table["yes"] = table["n_yes"] / max(sizes[0], 1) * 100
    table["no"] = table["n_no"] / max(sizes[1], 1) * 100
    return table, *sizes


def salary_distribution(
    ads: pd.DataFrame,
    column: str,
    groups: list[str] | None = None,
    min_ads: int = MIN_SALARY_ADS,
    sort_by: str = "salary_annual",
) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    """Spread of the minimum, midpoint and maximum of the published salaries of each group.

    The three are kept apart, each with one value per ad, instead of pooled: pooling would
    triple the sample on paper. An ad with a single amount counts the same in the three.

    Args:
        ads: Enriched ads.
        column: Column to group by (``role``, ``sector``, ``skills``). If it holds lists (skills),
            an ad counts once for each value.
        groups: Groups to show, all of them, also those without any salary; ``None`` for those
            with at least ``min_ads`` salaries.
        min_ads: Groups with fewer salaries get no statistics, only their ads.
        sort_by: Measure whose median sorts the groups.

    Returns:
        - Groups: ``group`` and ``n`` (ads with a salary), from the highest median to the
          lowest, with the groups without salaries last.
        - Statistics: one row per group and ``measure`` (see ``SALARY_MEASURES``) with ``low``,
          ``q1``, ``median``, ``q3`` and ``high`` (the real extremes).
        - Number of ads used.
    """
    data = ads[ads["salary_annual"].notna()].explode(column)
    data = data[data[column].notna() if groups is None else data[column].isin(groups)]
    grouped = data.groupby(column)
    order = pd.DataFrame({"n": grouped.size(), "median": grouped[sort_by].median()})
    order = order[order["n"] >= min_ads] if groups is None else order.reindex(groups)
    order["n"] = order["n"].fillna(0).astype(int)
    order = order.sort_values("median", ascending=False, na_position="last")
    rows = [
        {
            "group": group,
            "measure": measure,
            "low": values.min(),
            "q1": values.quantile(0.25),
            "median": values.median(),
            "q3": values.quantile(0.75),
            "high": values.max(),
        }
        for group in order.index[order["n"] >= min_ads]
        for measure in SALARY_MEASURES
        for values in [data.loc[data[column] == group, measure]]
    ]
    stats = pd.DataFrame(rows, columns=["group", "measure", "low", "q1", "median", "q3", "high"])
    table = order.rename_axis("group").reset_index()[["group", "n"]]
    return table, stats, data.index.nunique()


def band_distribution(
    ads: pd.DataFrame, group: str, band_col: str, bands: list[str]
) -> tuple[pd.DataFrame, int]:
    """Share of each band within each group (both known), e.g. work mode x salary band.

    Args:
        ads: Enriched ads.
        group: Column of the groups.
        band_col: Column of the bands.
        bands: Band labels, in order.

    Returns:
        Table group x band with the % of ads of the group (rows add up to 100), with the
        number of ads per group in the ``n`` column, and the total number of ads used.
    """
    data = ads[(ads[group] != "sin dato") & (ads[band_col] != "sin dato")]
    table = pd.crosstab(data[group], data[band_col]).reindex(columns=bands, fill_value=0)
    n = table.sum(axis=1)
    share = table.div(n, axis=0) * 100
    share["n"] = n
    return share, len(data)


# Data science, AI and data analysis jobs: the ones that the rankings and the lists of ads are
# about (choice of the user)
DATA_SCIENCE_ROLES = ("data scientist", "ML/AI engineer", "data analyst")


def _count_levels(ads: pd.DataFrame, column: str, levels: Sequence[str]) -> pd.DataFrame:
    """Ads per value of a column: ``ads`` and one column per seniority level."""
    counts = pd.crosstab(ads[column], ads["seniority"]).reindex(columns=list(levels), fill_value=0)
    counts.insert(0, "ads", ads.groupby(column).size())
    return counts


def company_ranking(ads: pd.DataFrame, levels: Sequence[str]) -> pd.DataFrame:
    """Ads per company, most first, split by seniority level.

    Args:
        ads: Enriched ads with ``company``, ``sector``, ``seniority`` and ``updated``.
        levels: Seniority levels, one column each.

    Returns:
        One row per company: ``company``, ``ads``, one column per level, ``sector`` and
        ``last`` (latest publication date), sorted by ads and then by name.
    """
    known = ads.dropna(subset=["company"])
    table = _count_levels(known, "company", levels)
    groups = known.groupby("company")
    table["sector"] = groups["sector"].first()
    table["last"] = groups["updated"].max()
    table = table.reset_index()
    table["key"] = table["company"].str.lower()
    table = table.sort_values(by=["ads", "key"], ascending=[False, True])
    return table.drop(columns="key").reset_index(drop=True)


def sector_ranking(
    ads: pd.DataFrame, levels: Sequence[str], last: str | None = None
) -> pd.DataFrame:
    """Ads and companies per sector, most ads first, split by seniority level.

    Args:
        ads: Enriched ads with ``sector``, ``company`` and ``seniority``.
        levels: Seniority levels, one column each.
        last: A sector to put at the end whatever its size (e.g. the unclassified one).

    Returns:
        One row per sector: ``sector``, ``ads``, one column per level and ``companies``.
    """
    known = ads.dropna(subset=["company"])
    table = _count_levels(known, "sector", levels)
    table["companies"] = known.groupby("sector")["company"].nunique()
    table = table.reset_index()
    table["is_last"] = table["sector"] == last
    table = table.sort_values(by=["is_last", "ads", "sector"], ascending=[True, False, True])
    return table.drop(columns="is_last").reset_index(drop=True)


# %% FAVORITE COMPANIES

# Portals copy the same vacancy, and publish it again with a later date. The same title in the
# same company counts as a new vacancy only after this time
REPOST_DAYS = 90

# Years shown at least in the trend, so that the chart is ready for the next ones
MIN_YEARS = 3


def unique_vacancies(ads: pd.DataFrame) -> pd.DataFrame:
    """One row per vacancy: without the copies of the same ad in other portals.

    The copies have the same company and title (case and accents do not matter) and were published
    less than :data:`REPOST_DAYS` days after the first one, which is the one kept: its date is the
    closest to the real one. It takes the salary of a copy if it has none.

    Args:
        ads: Ads with ``company`` (unified), ``title``, ``updated`` and ``salary``.

    Returns:
        The vacancies, in the order of publication; those without a date, at the end.
    """
    if ads.empty:
        return ads
    data = ads.assign(_title=ads["title"].map(normalize_text)).sort_values(
        "updated", na_position="last", kind="stable", ignore_index=True
    )
    vacancies: dict[object, int] = {}
    number = 0
    for _, copies in data.groupby(["company", "_title"], sort=False):
        first = None
        for label, published in copies["updated"].items():
            is_new = pd.notna(published) and (
                first is not None and (published - first).days >= REPOST_DAYS
            )
            if first is None or is_new:
                number += 1
                # Without any date, all the copies are the same vacancy
                first = published if pd.notna(published) else pd.Timestamp.max
            vacancies[label] = number
    data["_vacancy"] = data.index.map(vacancies)
    salary_columns = [c for c in ("salary", "salary_eur") if c in data]
    with_salary = data[data["salary"].notna()].drop_duplicates("_vacancy").set_index("_vacancy")
    out = data.drop_duplicates("_vacancy").copy()
    missing = out["salary"].isna()
    for column in salary_columns:
        found = out["_vacancy"].map(with_salary[column]).astype(object)
        out[column] = out[column].astype(object).mask(missing, found)
    return out.drop(columns=["_title", "_vacancy"]).reset_index(drop=True)


def vacancies_by_period(
    ads: pd.DataFrame, followed: dict[str, date], today: date, period: str
) -> pd.DataFrame:
    """Vacancies published by each company per month or year, telling the complete ones apart.

    A period is complete if the company was followed from its first day and it is over. Before
    that, only the ads still open on the first download are known, so the figure falls short.

    Args:
        ads: Vacancies (:func:`unique_vacancies`).
        followed: First download of each company; a company without one has no complete period.
        today: Day of the analysis.
        period: ``"M"`` for months or ``"Y"`` for years.

    Returns:
        Columns ``company``, ``year``, ``month`` (1 for the years), ``ads`` and ``complete``.
        The years before the one of the first download are left out. An incomplete period
        without ads has no row, since nothing is known about it; a complete one has a zero.
    """
    current = pd.Period(today, period)
    first_year = min(followed.values(), default=today).year
    dated = ads.dropna(subset=["updated"])
    dated = dated[dated["updated"].dt.year >= first_year]
    counts = dated.groupby(["company", dated["updated"].dt.to_period(period)]).size().to_dict()
    complete = {
        (company, p)
        for company, start in followed.items()
        for p in pd.period_range(pd.Period(start, period), current, freq=period)
        if p.start_time.date() >= start and p < current
    }
    rows = [
        (company, p.year, p.month if period == "M" else 1, counts.get((company, p), 0),
         (company, p) in complete)
        for company, p in sorted({*counts, *complete})
    ]  # fmt: skip
    return pd.DataFrame(rows, columns=["company", "year", "month", "ads", "complete"])


def company_calendar(
    periods: pd.DataFrame, names: list[str], column: str, values: list[int]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Table company x month of the year, or company x year, ready for a heatmap.

    Args:
        periods: Table of :func:`vacancies_by_period`.
        names: Companies, in the order of the rows; all of them appear.
        column: ``"month"`` or ``"year"``.
        values: Columns of the table; all of them appear.

    Returns:
        The mean of the ads of the complete periods and, for the cells without any, that of the
        incomplete ones; and a boolean table with the cells that only have incomplete periods.
        Cells without data are missing.
    """

    def _table(part: pd.DataFrame) -> pd.DataFrame:
        table = part.pivot_table(index="company", columns=column, values="ads", aggfunc="mean")
        return table.reindex(index=names, columns=values).astype(float)

    complete = _table(periods[periods["complete"]])
    partial = _table(periods[~periods["complete"]])
    only_partial = complete.isna() & partial.notna()
    return complete.where(complete.notna(), partial), only_partial


def share_by_company(
    ads: pd.DataFrame, names: list[str], column: str, values: list[str]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """% of the vacancies of each company with each value of a column.

    Args:
        ads: Vacancies; only those that should count in the total.
        names: Companies, in the order of the rows; all of them appear.
        column: Column of the values; if it holds lists (skills), a vacancy can have several.
        values: Values, in the order of the columns.

    Returns:
        The shares (missing for a company without vacancies) and the number of vacancies.
    """
    totals = ads.groupby("company").size().reindex(names, fill_value=0)
    exploded = ads.explode(column)
    counts = pd.crosstab(exploded["company"], exploded[column])
    counts = counts.reindex(index=names, columns=values, fill_value=0)
    return counts.div(totals.where(totals > 0), axis=0) * 100, counts


def company_summary(ads: pd.DataFrame, names: list[str], today: date) -> pd.DataFrame:
    """Headline figures of each company, to compare them.

    Args:
        ads: Enriched vacancies.
        names: Companies, in the order of the rows; all of them appear.
        today: Day of the analysis.

    Returns:
        One row per company: ``ads``, ``last_30`` (published in the last 30 days), ``data``
        (data science, AI and analysis), ``cyber`` (cybersecurity), ``both`` (those of
        cybersecurity that join it with data), ``with_level`` and ``senior`` (senior or above),
        ``with_mode`` and ``remote`` (remote or hybrid), ``salaries`` and ``salary`` (median of
        the midpoints) and ``last`` (latest publication).
    """
    since = pd.Timestamp(today) - pd.Timedelta(days=30)
    level, mode = ads["seniority"], ads["work_mode"]
    flags = pd.DataFrame(
        {
            "company": ads["company"],
            "ads": True,
            "last_30": ads["updated"] >= since,
            "data": ads["role"].isin(DATA_SCIENCE_ROLES),
            "cyber": (ads["role"] == CYBER_ROLE) | ads["cyber_data"].astype(bool),
            "both": ads["cyber_data"],
            "with_level": level != NOT_STATED,
            "senior": level.isin(["senior", "lead", "principal"]),
            "with_mode": mode != NOT_STATED,
            "remote": mode.isin(["remoto", "híbrido"]),
            "salaries": ads["salary_annual"].notna(),
        }
    )
    table = flags.groupby("company").sum().reindex(names, fill_value=0).astype(int)
    groups = ads.groupby("company")
    table["salary"] = groups["salary_annual"].median()
    table["last"] = groups["updated"].max()
    return table
