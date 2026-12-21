"""Dashboard of the favorite companies: their ads, when they hire and how they compare.

Everything is computed from the list of favorites, so marking another company is enough to add it.
The charts have one row per company and color means quantity, never a company, so they work the
same with two favorites as with twenty.

The page names the companies the user is interested in: it is private and git ignores it.
"""

import html
import logging
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go

from job_vacancies import ads as saved_ads
from job_vacancies import analysis, areas, companies, employers, enrichment, favorites, remote
from job_vacancies.config import DASHBOARDS_DIR, source_dir
from job_vacancies.sources import jooble_companies
from job_vacancies.text import normalize_text
from job_vacancies.visualization import dashboards as base
from job_vacancies.visualization import table_filters

logger = logging.getLogger(__name__)

NAME = "empresas_favoritas"

# Light to dark, for the complete periods and for the incomplete ones or the low samples
BLUES = [[0.0, "#f4f8fe"], [0.15, "#cce3fd"], [0.4, "#84b9f3"], [0.7, "#2370cd"], [1.0, "#0f4a96"]]
GRAYS = [[0.0, "#f7f7f7"], [1.0, "#b5b5b5"]]

# Height of a row and of the rest of a heatmap, in pixels
ROW = 34
FRAME = 110

TOP_SKILLS = 20
MAX_LABEL = 26

_MODES = {"remoto": "Remoto", "híbrido": "Híbrido"}


# %% CHARTS


def _label(name: str, n: int | None = None) -> str:
    """Company name for an axis, shortened, with its sample."""
    short = name if len(name) <= MAX_LABEL else name[: MAX_LABEL - 1].rstrip() + "…"
    if n is None:
        return short
    low = ", muestra baja" if 0 < n < analysis.LOW_SAMPLE_ADS else ""
    return f"{short} (n={n}{low})"


def _heatmap(
    color: pd.DataFrame,
    text: pd.DataFrame,
    hover: pd.DataFrame,
    muted: pd.DataFrame,
    title: str,
    top: float | None = None,
) -> go.Figure:
    """Heatmap with one row per company; the muted cells go in gray.

    Args:
        color: Value that gives the color; the missing cells are blank.
        text: Text of each cell.
        hover: Tooltip of each cell.
        muted: Cells to draw in gray.
        title: Title.
        top: Value of the darkest color (default: the largest one).
    """
    largest = color.max().max()
    top = top or (float(largest) if pd.notna(largest) and largest > 0 else 1.0)
    fig = go.Figure()
    # Positions instead of names: two long names could be shortened to the same one
    rows = list(range(len(color)))
    for part, scale in ((~muted, BLUES), (muted, GRAYS)):
        fig.add_trace(
            go.Heatmap(
                z=color.where(part).to_numpy(),
                x=[str(c) for c in color.columns],
                y=rows,
                zmin=0,
                zmax=top,
                colorscale=scale,
                showscale=False,
                xgap=2,
                ygap=2,
                text=text.where(part, "").to_numpy(),
                texttemplate="%{text}",
                textfont={"size": 11},
                customdata=hover.to_numpy(),
                hovertemplate="%{customdata}<extra></extra>",
                hoverongaps=False,
            )
        )
    base._layout(fig, title, ROW * len(rows) + FRAME)
    fig.update_layout(margin={"t": 85, "b": 20})
    fig.update_yaxes(
        tickvals=rows,
        ticktext=list(color.index),
        range=[len(rows) - 0.5, -0.5],
        showgrid=False,
        zeroline=False,
    )
    # Every column shows, also the empty ones
    fig.update_xaxes(
        type="category", range=[-0.5, len(color.columns) - 0.5], side="top", showgrid=False
    )
    return fig


def _calendar_chart(
    periods: pd.DataFrame, names: list[str], column: str, values: list[int], title: str
) -> go.Figure:
    """Vacancies of each company by month of the year or by year."""
    table, partial = analysis.company_calendar(periods, names, column, values)
    # Against the best period of the company itself: otherwise a large one would leave the rest
    # blank, and what matters is when each one hires
    best = table.where(~partial).max(axis=1)
    best = best.where(best > 0, table.max(axis=1))
    color = table.div(best.where(best > 0), axis=0).clip(upper=1) * 100
    color = color.where(table != 0, 0)  # a company without vacancies has no best period
    heads = [analysis.MONTHS_ES[v - 1] if column == "month" else str(v) for v in values]
    text = table.map(lambda v: "" if pd.isna(v) else base._fmt(v, 0 if v == round(v) else 1))
    hover = pd.DataFrame(
        {
            value: [
                f"<b>{html.escape(name)}</b><br>{head}: "
                + (
                    "sin datos"
                    if pd.isna(table.loc[name, value])
                    else f"{text.at[name, value]!s} vacantes"
                    + (" (dato incompleto)" if partial.loc[name, value] else "")
                )
                for name in names
            ]
            for value, head in zip(values, heads, strict=True)
        },
        index=names,
    )
    labels = [_label(name) for name in names]
    for frame in (color, text, hover, partial):
        frame.index, frame.columns = pd.Index(labels), pd.Index(heads)
    return _heatmap(color, text, hover, partial, title, 100)


def _share_chart(
    ads: pd.DataFrame,
    names: list[str],
    column: str,
    values: list[str],
    title: str,
    heads: dict[str, str] | None = None,
) -> go.Figure:
    """% of the vacancies of each company with each value of a column."""
    share, counts = analysis.share_by_company(ads, names, column, values)
    totals = ads.groupby("company").size().reindex(names, fill_value=0)
    heads = heads or {}
    hover = pd.DataFrame(
        {
            value: [
                f"<b>{html.escape(name)}</b><br>{html.escape(heads.get(value, value))}: "
                f"{counts.at[name, value]!s} de {int(totals[name])} vacantes"
                for name in names
            ]
            for value in values
        },
        index=names,
    )
    text = share.map(lambda v: "" if pd.isna(v) else base._fmt(v))
    low = pd.DataFrame({value: totals < analysis.LOW_SAMPLE_ADS for value in values}, index=names)
    labels = [_label(name, int(totals[name])) for name in names]
    columns = [heads.get(value, value) for value in values]
    for frame in (share, text, hover, low):
        frame.index, frame.columns = pd.Index(labels), pd.Index(columns)
    fig = _heatmap(share, text, hover, low, title)
    if len(values) > 8:
        fig.update_xaxes(tickangle=-40)
        fig.update_layout(height=ROW * len(names) + FRAME + 85, margin={"t": 170, "b": 20})
        # Above the slanted labels; in pixels, whatever the height of the chart
        fig.update_layout(title={"y": 1, "yanchor": "top", "yref": "container", "pad": {"t": 16}})
    return fig


def _market_charts() -> list[go.Figure]:
    """Seasonality of the whole market, as a reference while the favorites have no history."""
    indeed = source_dir("indeed") / "job_postings_ES.parquet"
    ine = source_dir("ine") / "vacancies_by_region.parquet"
    if not indeed.is_file() or not ine.is_file():
        return []
    months = analysis.indeed_month_profile(pd.read_parquet(indeed)).groupby("month")["vs_year"]
    profile = analysis.quarter_profile(pd.read_parquet(ine), "region", "vacancies", since=2014)
    quarters = profile[profile["region"] == analysis.INE_MADRID].set_index("quarter")["vs_year"]
    figures = []
    for data, heads, title in (
        (months.mean(), analysis.MONTHS_ES, "España: ofertas nuevas por mes (Indeed)"),
        (quarters, ["T1", "T2", "T3", "T4"], "Madrid: vacantes por trimestre (INE)"),
    ):
        fig = go.Figure(
            go.Bar(
                x=[heads[int(i) - 1] for i in data.index],
                y=data.to_numpy(),
                marker={"color": [base.BLUE if v >= 0 else base.RED for v in data]},
                text=[base._signed(v, 0) for v in data],
                textposition="outside",
                cliponaxis=False,
                hovertemplate="%{x}: %{y:+.1f} % frente a la media del año<extra></extra>",
            )
        )
        base._layout(fig, f"{title}<br><sup>% frente a la media de su año</sup>", 320)
        fig.update_layout(margin={"t": 80})
        fig.update_yaxes(ticksuffix=" %", zeroline=True)
        figures.append(fig)
    return figures


# %% TABLES


def _summary_table(
    summary: pd.DataFrame,
    sectors: dict[str, str],
    followed: dict[str, date],
    names: dict[str, list[str]],
) -> str:
    """One row per company with the figures to compare them."""

    def share(part: int, total: int) -> str:
        """% and its sample, gray when the sample is low."""
        if total == 0:
            return "<td data-v='sin dato'></td>"
        low = " class='low'" if total < analysis.LOW_SAMPLE_ADS else ""
        return f"<td{low}><b>{base._fmt(part / total * 100)} %</b> <small>de {total}</small></td>"

    rows = ""
    for name, r in summary.iterrows():
        start = followed.get(str(name))
        salary = "<td></td>"
        if r["salaries"]:
            low = " class='low'" if r["salaries"] < analysis.LOW_SAMPLE_ADS else ""
            salary = f"<td{low}><b>{base._fmt(r['salary'])} €</b> <small>n={int(r['salaries'])}</small></td>"
        variants = html.escape(", ".join(names[str(name)]), quote=True)
        rows += (
            f"<tr><td title='{variants}'><b>{html.escape(str(name))}</b></td>"
            f"<td>{html.escape(sectors.get(str(name), companies.NOT_CLASSIFIED))}</td>"
            f"<td><b>{int(r['ads'])}</b></td><td>{int(r['last_30'])}</td>"
            + share(int(r["data"]), int(r["ads"]))
            + share(int(r["cyber"]), int(r["ads"]))
            + f"<td>{int(r['both'])}</td>"
            + share(int(r["senior"]), int(r["with_level"]))
            + share(int(r["remote"]), int(r["with_mode"]))
            + salary
            + f"<td class='day'>{base._day(r['last'])}</td>"
            f"<td class='day'>{start.isoformat() if start else 'pendiente'}</td></tr>"
        )
    return (
        "<div class='tablewrap summary'><table><thead><tr><th>Empresa</th><th>Sector</th>"
        "<th>Vacantes</th><th>Últimos 30 días</th><th>Datos e IA</th><th>Ciberseguridad</th><th>Ambas a la vez</th><th>Senior o más</th>"
        "<th>Remoto o híbrido</th><th>Salario mediano</th><th>Última</th><th>Seguida desde</th>"
        f"</tr></thead><tbody>{rows}</tbody></table></div>"
    )


CSS = """
.summary { max-height: 720px; }
.summary small { color: #666666; white-space: nowrap; }
.summary td.low, .summary td.low b { color: #8a8a8a; font-weight: 400; }
/* One more column than the tables by level */
.favs .ads th:nth-child(2) { width: 24%; }
.favs .ads th:nth-child(7) { width: 96px; }
"""


# %% PAGE


def _followed(names: dict[str, list[str]], state: dict[str, dict[str, object]]) -> dict[str, date]:
    """Day of the first download of each company, with any of its names."""
    followed = {}
    for group, known in names.items():
        starts = [str(state[n]["first"]) for n in map(normalize_text, known) if n in state]
        if starts:
            followed[group] = datetime.fromisoformat(min(starts)).date()
    return followed


def favorite_ads(
    company_ads: pd.DataFrame, ads: pd.DataFrame, names: dict[str, list[str]]
) -> pd.DataFrame:
    """Vacancies of the favorites, from their own searches and from the daily one.

    Args:
        company_ads: Ads of the searches by company (``ads.load`` of ``COMPANY_ADS``).
        ads: Ads of the daily searches, which add the remote ones of the rest of Spain.
        names: Names of each favorite (``favorites.names_by_group``).

    Returns:
        Enriched vacancies, without copies, with ``company`` unified and ``area``.
    """
    frames = [frame for frame in (company_ads, ads) if not frame.empty]
    if not frames:
        return pd.DataFrame()
    found = favorites.add_group(pd.concat(frames, ignore_index=True).drop_duplicates("id"), names)
    if found.empty:
        return pd.DataFrame()
    # Before joining the copies: one under the right company may exist
    wrong = [
        employers.is_other_company(snippet, names[company])
        for snippet, company in zip(found["snippet"], found["company"], strict=True)
    ]
    if any(wrong):
        logger.info(
            "%d ads of the favorites left out: their text names another company", sum(wrong)
        )
    found = found[[not other for other in wrong]]
    if found.empty:
        return pd.DataFrame()
    found = remote.add_area(found.reset_index(drop=True))
    # Separately, so that the remote copy of an ad does not hide the one of Madrid
    madrid = found["area"] == remote.MADRID
    unique = [analysis.unique_vacancies(found[part]) for part in (madrid, ~madrid)]
    joined = pd.concat([part for part in unique if not part.empty], ignore_index=True)
    return enrichment.confirm_architects(enrichment.enrich(joined))


def _jobs_and_levels(
    page: base._Page, madrid: pd.DataFrame, order: list[str], area: areas.Area
) -> None:
    """Add how the vacancies of an area are split by job and by level in each company."""
    page.add(f"<h3>{area.name}</h3>")
    target = madrid[area.target(madrid)]
    if target.empty:
        page.add("<p class='source'>Ninguna vacante de esta área en tus favoritas.</p>")
        return

    def title(text: str) -> str:
        return base._counter(
            f"{area.name} · {text}: % de esas vacantes en cada empresa",
            len(target), len(madrid), area.jobs,
        )  # fmt: skip

    charts = []
    if not area.single_role:
        roles = [role for role in base.ROLE_ORDER if (target["role"] == role).any()]
        if area is areas.DATA:
            roles = list(analysis.DATA_SCIENCE_ROLES)
        charts.append(_share_chart(target, order, "role", roles, title("Puestos")))
    charts.append(
        _share_chart(
            target, order, "seniority", base.SENIORITY_ORDER, title("Nivel"), base.SENIORITY_NAMES
        )
    )
    page.charts(charts)


def build_page(
    ads: pd.DataFrame,
    names: dict[str, list[str]],
    path: Path,
    followed: dict[str, date] | None = None,
    sectors: dict[str, str] | None = None,
    today: date | None = None,
    market: list[go.Figure] | None = None,
) -> Path:
    """Write the dashboard of the favorite companies.

    Args:
        ads: Vacancies (:func:`favorite_ads`); may be empty.
        names: Names of each favorite; may be empty.
        path: Destination ``.html`` file.
        followed: Day of the first download of each company.
        sectors: Sector of each company.
        today: Build date (default: today).
        market: Charts of the seasonality of the market.

    Returns:
        The path written.
    """
    today = today or date.today()
    followed, sectors = followed or {}, sectors or {}
    page = base._Page()
    base._open_page(
        page,
        "Tus empresas favoritas",
        f"Generado el {today:%d-%m-%Y}. Página privada: no se sube al repositorio. Ver también "
        f"<a href='{base.JOOBLE_NAME}.html'>tus ofertas</a> y "
        f"<a href='{base.HISTORY_NAME}.html'>el dashboard histórico</a>.",
        [
            ("resumen", "Comparación"),
            ("frecuencia", "Cuándo contratan"),
            ("puestos", "Puestos y niveles"),
            ("skills", "Skills"),
            ("salarios", "Salarios"),
            ("ofertas", "Ofertas"),
        ],
    )
    if not names or ads.empty:
        page.add(
            "<p class='warn'>"
            + (
                "Todavía no hay vacantes descargadas de tus favoritas: lanza "
                "<code>invoke collect.daily</code>."
                if names
                else "No tienes empresas favoritas. Marca una con "
                '<code>invoke company.favorite "nombre"</code>.'
            )
            + "</p>"
        )
        return base._write(page, path)

    # The charts describe Madrid, like those of the other dashboard
    madrid = ads[ads["area"] == remote.MADRID]
    sizes = madrid.groupby("company").size()
    order = sorted(names, key=lambda name: (-int(sizes.get(name, 0)), normalize_text(name)))
    total = len(madrid)
    first = min(followed.values(), default=today)

    page.add(
        f"<h2 id='resumen'>Comparación de {len(order)} empresas</h2>"
        f"<p class='source'>{base._fmt(total)} vacantes en la Comunidad de Madrid de cualquier "
        "puesto, sin contar las copias de la misma vacante en otros portales o con otro nombre de "
        "la empresa, ni las ofertas cuyo texto nombra a otra empresa. «Datos e IA» son las de data scientist, ML/AI engineer y data analyst; «Ciberseguridad», las "
        "de ese rol, y «Ambas a la vez», el número de puestos que juntan los dos mundos (también "
        "cuentan en su rol). "
        "«Senior o más» y «Remoto o híbrido» se calculan sobre las vacantes que dicen el nivel o "
        f"la modalidad. En gris, muestra baja (menos de {analysis.LOW_SAMPLE_ADS}). Pasa el ratón "
        "por una empresa para ver los nombres que agrupa.</p>"
        + _summary_table(analysis.company_summary(madrid, order, today), sectors, followed, names)
    )

    years = list(range(first.year, max(today.year, first.year + analysis.MIN_YEARS - 1) + 1))
    by_month = analysis.vacancies_by_period(madrid, followed, today, "M")
    by_year = analysis.vacancies_by_period(madrid, followed, today, "Y")
    subtitle = "<br><sup>El color compara cada empresa consigo misma · gris: dato incompleto</sup>"
    page.add(
        "<h2 id='frecuencia'>Cuándo contratan</h2>"
        f"<p class='warn'>Las vacantes se guardan desde el {first:%d-%m-%Y}. De los periodos que no "
        "se han seguido enteros solo se conocen las vacantes que seguían abiertas en la primera "
        "descarga, así que salen en gris y no sirven para comparar meses. Para saber qué meses "
        "contrata más cada empresa hace falta al menos un año de descargas, y dos para ver la "
        "tendencia.</p>"
    )
    page.charts(
        [
            _calendar_chart(
                by_month, order, "month", list(range(1, 13)),
                "Vacantes publicadas por mes del año (media de los años completos)" + subtitle,
            ),
            _calendar_chart(
                by_year, order, "year", years, "Vacantes publicadas por año" + subtitle
            ),
        ]
    )  # fmt: skip
    if market:
        page.add(
            "<p class='source'>Mientras no haya histórico propio, esta es la estacionalidad de todo "
            "el mercado, no la de tus empresas:</p>"
        )
        page.charts(market, pairs=[(0, 1)] if len(market) == 2 else [])

    # Only the target roles, also in the total: among every job of a company they are so few that
    # the shares would all be close to zero
    page.add("<h2 id='puestos'>Puestos y niveles</h2>")
    for area in areas.AREAS:
        _jobs_and_levels(page, madrid, order, area)

    page.add("<h2 id='skills'>Skills</h2>")
    with_skills = madrid[madrid["skills"].str.len() > 0]
    top = [str(s) for s in with_skills["skills"].explode().value_counts().head(TOP_SKILLS).index]
    if top:
        page.charts(
            [
                _share_chart(
                    with_skills, order, "skills", top,
                    base._counter(
                        f"Las {len(top)} skills más pedidas: % de las vacantes de cada empresa",
                        len(with_skills), total, "con alguna skill, de cualquier puesto",
                    ),
                )
            ]
        )  # fmt: skip

    page.add("<h2 id='salarios'>Salarios</h2>")
    salaries, used = base._salary_boxes(madrid, "company", order, ("salary_max",))
    salaries.update_layout(
        title_text=base._counter(
            "Empresa vs salario: máximo de cada vacante", used, total,
            f"con salario, de cualquier puesto; con menos de {analysis.MIN_SALARY_ADS}, solo los "
            "puntos",
        )
    )  # fmt: skip
    page.charts([salaries])

    ads = ads.assign(sector=ads["company"].map(sectors).fillna(companies.NOT_CLASSIFIED))
    page.add(
        "<h2 id='ofertas'>Ofertas de tus áreas en tus favoritas</h2>"
        "<p class='source'>Sin las junior, de la más reciente a la más antigua. Se ven las 10 "
        "primeras de cada área; desliza para ver el resto y pulsa en ▾ para filtrar. La fecha es la "
        "de la primera publicación que se conoce.</p>"
    )
    for area in areas.AREAS:
        listed = ads[area.target(ads) & (ads["seniority"] != "junior")]
        listed = listed.sort_values("updated", ascending=False)
        remotes = int((listed["area"] != remote.MADRID).sum())
        page.add(
            f"<details class='level favs' open><summary>{area.name} <span>"
            f"{base._fmt(len(listed))} ofertas, {remotes} remotas del resto de España</span>"
            "</summary><div class='tablewrap fit10'>"
            + base._ads_table(listed, with_level=True)
            + "</div></details>"
        )
    page.add(f"<style>{table_filters.CSS}{CSS}</style>{table_filters.SCRIPT}")
    return base._write(page, path)


def build(folder: Path | None = None) -> Path:
    """Build the dashboard from the saved ads and the current favorites.

    Args:
        folder: Destination folder (default: ``dashboards/``).

    Returns:
        Path of the dashboard written.
    """
    table = companies.load()
    names = favorites.names_by_group(table)
    ads = favorite_ads(saved_ads.load(snapshots=saved_ads.COMPANY_ADS), saved_ads.load(), names)
    return build_page(
        ads,
        names,
        (folder or DASHBOARDS_DIR) / f"{NAME}.html",
        followed=_followed(names, jooble_companies.load_state()),
        sectors=_sectors(table, names),
        market=_market_charts(),
    )


def _sectors(table: pd.DataFrame, names: dict[str, list[str]]) -> dict[str, str]:
    """Sector of each favorite: the first known one among its variants."""
    known = table[table["sector"] != companies.NOT_CLASSIFIED]
    by_name = {
        normalize_text(name): str(sector)
        for name, sector in zip(known["company"], known["sector"], strict=True)
    }
    found = {}
    for group, variants in names.items():
        sectors = [by_name[n] for n in map(normalize_text, variants) if n in by_name]
        if sectors:
            found[group] = sectors[0]
    return found
