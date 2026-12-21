"""Historical job vacancies dashboard: one self-contained HTML file, organised by source.

The page embeds plotly.js once, so it opens offline. Every text shown in the page is in
Spanish; the data comes from the parquet files saved by ``job_vacancies.sources``.
"""

import html
import logging
from collections.abc import Iterable
from datetime import date
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from job_vacancies import (
    ai_training,
    analysis,
    areas,
    careers,
    companies,
    currency,
    enrichment,
    remote,
    skills,
)
from job_vacancies import ads as saved_ads
from job_vacancies.config import DASHBOARDS_DIR, source_dir
from job_vacancies.visualization import table_filters

logger = logging.getLogger(__name__)

# File names (without .html) of the two dashboards: they are built at different paces
HISTORY_NAME = "historico_vacantes"
JOOBLE_NAME = "ofertas_jooble"

# Palette (reference dataviz palette, light mode): fixed slots, never cycled
BLUE = "#257de0"
BLUE_LIGHT = "#9dc8f7"
ORANGE = "#f47230"
RED = "#ec4647"
GRAY = "#c2c2c2"
GRAY_LIGHT = "#e7e7e7"
INK = "#191919"
INK_2 = "#666666"

# Diverging scale for "% against the mean": red (below) - gray - blue (above)
DIVERGING = [
    [0.0, "#c93a3b"],
    [0.25, "#f19c9c"],
    [0.5, "#efefef"],
    [0.75, "#84b9f3"],
    [1.0, "#1757ac"],
]

FONT = "system-ui, -apple-system, 'Segoe UI', sans-serif"


# %% HELPERS


def _layout(fig: go.Figure, title: str, height: int = 380) -> go.Figure:
    """Apply the shared look: recessive grid, system font, compact margins."""
    fig.update_layout(
        title={"text": title, "font": {"size": 15, "color": INK}, "x": 0, "xanchor": "left"},
        height=height,
        font={"family": FONT, "size": 12, "color": INK_2},
        plot_bgcolor="white",
        paper_bgcolor="white",
        margin={"l": 60, "r": 20, "t": 50, "b": 40},
        hoverlabel={"font": {"family": FONT}},
        separators=",.",
    )
    fig.update_xaxes(showgrid=False, linecolor=GRAY, ticks="outside", tickcolor=GRAY)
    fig.update_yaxes(gridcolor=GRAY_LIGHT, zerolinecolor=GRAY, linecolor=GRAY)
    return fig


def _fmt(value: float, decimals: int = 0) -> str:
    """Format a number the Spanish way: dot for thousands, comma for decimals."""
    text = f"{value:,.{decimals}f}"
    return text.replace(",", "_").replace(".", ",").replace("_", ".")


def _signed(value: float, decimals: int = 1) -> str:
    """Format a percentage change with its sign."""
    return ("+" if value > 0 else "") + _fmt(value, decimals) + " %"


def _quarter_label(ts: pd.Timestamp) -> str:
    """Return ``"T3 2025"`` for a quarter start date."""
    return f"T{ts.quarter} {ts.year}"


def _heatmap(
    z: pd.DataFrame, title: str, x_labels: list[str], hover_name: str, height: int
) -> go.Figure:
    """Diverging heatmap of "% against the mean", centred on zero."""
    limit = float(max(abs(z.min().min()), abs(z.max().max()), 1))
    text = z.map(lambda v: "" if pd.isna(v) else _signed(v, 0)).to_numpy()
    fig = go.Figure(
        go.Heatmap(
            z=z.to_numpy(),
            x=x_labels,
            y=[str(label) for label in z.index],
            zmin=-limit,
            zmax=limit,
            colorscale=DIVERGING,
            xgap=2,
            ygap=2,
            text=text,
            texttemplate="%{text}",
            textfont={"size": 11},
            colorbar={"title": "% vs media", "ticksuffix": " %", "thickness": 12},
            hovertemplate=f"{hover_name}: %{{y}}<br>%{{x}}: %{{text}}<extra></extra>",
        )
    )
    fig.update_yaxes(autorange="reversed", gridcolor="white")
    return _layout(fig, title, height)


def _growth_bars(
    growth: pd.DataFrame, group: str, labels: dict[str, str], highlight: Iterable[str], title: str
) -> go.Figure:
    """Horizontal bars of the year-on-year change, highlighted groups in full colour."""
    highlight = set(highlight)
    names = [labels.get(code, code) for code in growth[group]]
    colors = [
        (BLUE if value >= 0 else RED)
        if code in highlight
        else (BLUE_LIGHT if value >= 0 else "#f6b3b3")
        for code, value in zip(growth[group], growth["growth"], strict=True)
    ]
    fig = go.Figure(
        go.Bar(
            x=growth["growth"],
            y=names,
            orientation="h",
            marker={"color": colors, "line": {"width": 0}},
            text=[_signed(v) for v in growth["growth"]],
            textposition="outside",
            cliponaxis=False,
            customdata=growth[["last", "previous"]].to_numpy(),
            hovertemplate=(
                "%{y}<br>Últimos 4 trimestres: %{customdata[0]:,.0f}<br>"
                "4 anteriores: %{customdata[1]:,.0f}<extra></extra>"
            ),
        )
    )
    fig.update_xaxes(
        ticksuffix=" %", zeroline=True, zerolinecolor=INK_2, showgrid=True, gridcolor=GRAY_LIGHT
    )
    return _layout(fig, title, max(320, 26 * len(growth) + 90))


def _small_multiples(
    annual: pd.DataFrame,
    group: str,
    value: str,
    groups: list[str],
    labels: dict[str, str],
    title: str,
    y_title: str,
) -> go.Figure:
    """One small line chart per group, each with its own scale (levels differ a lot)."""
    cols = 3
    rows = -(-len(groups) // cols)
    fig = make_subplots(
        rows=rows,
        cols=cols,
        subplot_titles=[labels.get(g, g) for g in groups],
        vertical_spacing=0.16,
        horizontal_spacing=0.07,
    )
    for i, code in enumerate(groups):
        data = annual[annual[group] == code]
        fig.add_trace(
            go.Scatter(
                x=data["year"],
                y=data[value],
                mode="lines+markers",
                line={"color": BLUE, "width": 2},
                marker={"size": 6},
                customdata=data["yoy"].fillna(0),
                hovertemplate="%{x}: %{y:,.0f}<br>Variación anual: %{customdata:+.1f} %<extra></extra>",
                showlegend=False,
            ),
            row=i // cols + 1,
            col=i % cols + 1,
        )
    fig.update_annotations(font={"size": 12, "color": INK})
    fig.update_yaxes(rangemode="tozero", title_text="")
    fig.add_annotation(
        text=y_title,
        xref="paper",
        yref="paper",
        x=-0.05,
        y=0.5,
        textangle=-90,
        showarrow=False,
        font={"color": INK_2},
    )
    return _layout(fig, title, 260 * rows + 60)


# %% SECTIONS


def indeed_section(df: pd.DataFrame) -> tuple[list[go.Figure], list[str]]:
    """Charts and key findings of the Indeed Hiring Lab index."""
    annual = analysis.indeed_annual(df)
    colors = [BLUE_LIGHT if p else BLUE for p in annual["partial"]]
    bars = go.Figure(
        go.Bar(
            x=annual["year"],
            y=annual["index"],
            marker={"color": colors},
            text=[_fmt(v, 0) for v in annual["index"]],
            textposition="outside",
            customdata=annual[["yoy", "days"]].fillna(0).to_numpy(),
            hovertemplate=(
                "%{x}: índice medio %{y:.1f}<br>Variación anual: %{customdata[0]:+.1f} %"
                "<br>Días con dato: %{customdata[1]}<extra></extra>"
            ),
        )
    )
    bars.add_hline(
        y=100,
        line={"color": INK_2, "dash": "dot", "width": 1},
        annotation_text="1-feb-2020 = 100",
        annotation_position="top left",
    )
    _layout(bars, "Ofertas publicadas en Indeed: índice medio anual (desestacionalizado)")
    bars.update_yaxes(rangemode="tozero")

    profile = analysis.indeed_month_profile(df)
    months = analysis.MONTHS_ES
    lines = go.Figure()
    for year, data in profile.groupby("year"):
        lines.add_trace(
            go.Scatter(
                x=[months[m - 1] for m in data["month"]],
                y=data["vs_year"],
                mode="lines",
                line={"color": GRAY, "width": 1.5},
                name=str(year),
                hovertemplate=f"{year} %{{x}}: %{{y:+.1f}} %<extra></extra>",
            )
        )
    mean = profile.groupby("month")["vs_year"].mean().reset_index()
    lines.add_trace(
        go.Scatter(
            x=[months[m - 1] for m in mean["month"]],
            y=mean["vs_year"],
            mode="lines+markers",
            line={"color": BLUE, "width": 3},
            marker={"size": 8},
            name="Media",
            hovertemplate="Media %{x}: %{y:+.1f} %<extra></extra>",
        )
    )
    _layout(lines, "Estacionalidad: ofertas nuevas de cada mes frente a la media de su año")
    lines.update_yaxes(ticksuffix=" %", zeroline=True)
    lines.update_layout(legend={"orientation": "h", "y": -0.15})

    heat = profile.pivot(index="year", columns="month", values="vs_year")
    heatmap = _heatmap(
        heat,
        "Ofertas nuevas por mes y año (% frente a la media del año)",
        months,
        "Año",
        70 * len(heat) + 120,
    )

    best = mean.sort_values(by="vs_year")
    last_full = annual[~annual["partial"]].iloc[-1]
    current = annual.iloc[-1]
    findings = [
        f"Meses con más ofertas nuevas: <b>{months[int(best.iloc[-1]['month']) - 1]}</b> "
        f"({_signed(best.iloc[-1]['vs_year'])}) y <b>{months[int(best.iloc[-2]['month']) - 1]}</b> "
        f"({_signed(best.iloc[-2]['vs_year'])}) frente a la media del año.",
        f"Meses más flojos: <b>{months[int(best.iloc[0]['month']) - 1]}</b> "
        f"({_signed(best.iloc[0]['vs_year'])}) y <b>{months[int(best.iloc[1]['month']) - 1]}</b> "
        f"({_signed(best.iloc[1]['vs_year'])}).",
        f"Índice medio de {int(last_full['year'])}: {_fmt(last_full['index'], 1)} "
        f"({_signed(last_full['yoy'])} frente al año anterior). En {int(current['year'])} "
        f"(hasta {df['date'].max():%d-%m}) va en {_fmt(current['index'], 1)} "
        f"({_signed(current['yoy'])}).",
    ]
    return [bars, lines, heatmap], findings


def eurostat_section(df: pd.DataFrame) -> tuple[list[go.Figure], list[str]]:
    """Charts and key findings of the Eurostat vacancies by sector (Spain)."""
    labels = analysis.NACE_LABELS
    vacancies = analysis.eurostat_series(df, "JOBVAC")
    sections = vacancies[vacancies["sector"].isin(analysis.NACE_SECTIONS)]

    annual = analysis.annual_mean(vacancies, "sector", "value")
    focus = ["B-S", *analysis.NACE_FOCUS]
    multiples = _small_multiples(
        annual[annual["year"] >= 2010],
        "sector",
        "value",
        focus,
        labels,
        "Vacantes por sector: media anual de los trimestres",
        "Vacantes",
    )

    rate = analysis.annual_mean(analysis.eurostat_series(df, "JVR"), "sector", "value")
    last_year = int(rate["year"].max())
    latest = rate[(rate["year"] == last_year) & rate["sector"].isin(analysis.NACE_SECTIONS)]
    latest = latest.sort_values("value")
    rate_fig = go.Figure(
        go.Bar(
            x=latest["value"],
            y=[labels[c] for c in latest["sector"]],
            orientation="h",
            marker={
                "color": [BLUE if c in analysis.NACE_FOCUS else GRAY for c in latest["sector"]]
            },
            text=[_fmt(v, 1) + " %" for v in latest["value"]],
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{y}: %{x:.1f} %<extra></extra>",
        )
    )
    _layout(
        rate_fig,
        f"Tasa de vacantes por sector en {last_year} (vacantes / puestos totales)",
        26 * len(latest) + 90,
    )
    rate_fig.update_xaxes(ticksuffix=" %", showgrid=True, gridcolor=GRAY_LIGHT)

    growth = analysis.last_year_growth(sections, "sector", "value")
    start, end = growth.attrs["period"]
    growth_fig = _growth_bars(
        growth,
        "sector",
        labels,
        analysis.NACE_FOCUS,
        f"Qué sectores crecen: vacantes de {_quarter_label(start)} a {_quarter_label(end)} "
        "frente a los 4 trimestres anteriores",
    )

    top = growth.iloc[-1]
    bottom = growth.iloc[0]
    focus_growth = growth.set_index("sector").loc[
        [c for c in analysis.NACE_FOCUS if c in set(growth["sector"])], "growth"
    ]
    tic_rate = latest.set_index("sector")["value"].get("J")
    findings = [
        f"Sector que más crece: <b>{labels[top['sector']]}</b> ({_signed(top['growth'])}); "
        f"el que más cae: <b>{labels[bottom['sector']]}</b> ({_signed(bottom['growth'])}).",
        "Tus sectores: "
        + ", ".join(f"{labels[str(c)]} {_signed(float(v))}" for c, v in focus_growth.items())
        + ".",
    ]
    if tic_rate is not None:
        # latest is sorted from the lowest rate to the highest
        rank = len(latest) - list(latest["sector"]).index("J")
        findings.append(
            f"Tasa de vacantes en TIC en {last_year}: {_fmt(tic_rate, 1)} % "
            f"(puesto {rank} de {len(latest)} sectores; la media de España es "
            f"{_fmt(float(rate[(rate['year'] == last_year) & (rate['sector'] == 'B-S')]['value'].iloc[0]), 1)} %)."
        )
    findings.append(
        f"Último trimestre publicado por Eurostat: {_quarter_label(vacancies['date'].max())}. "
        "Eurostat no publica el sector de energía (D) para España; está en la sección del INE."
    )
    return [multiples, growth_fig, rate_fig], findings


def ine_section(regions: pd.DataFrame, sectors: pd.DataFrame) -> tuple[list[go.Figure], list[str]]:
    """Charts and key findings of the INE vacancies by region and by sector."""
    share = analysis.region_share(regions)
    madrid = go.Figure(
        go.Bar(
            x=share["year"],
            y=share["region"],
            marker={"color": BLUE},
            text=[_fmt(v, 0) for v in share["region"]],
            textposition="outside",
            customdata=share[["total", "share"]].to_numpy(),
            hovertemplate=(
                "%{x}: %{y:,.0f} vacantes en Madrid<br>España: %{customdata[0]:,.0f}"
                "<br>Peso de Madrid: %{customdata[1]:.1f} %<extra></extra>"
            ),
        )
    )
    _layout(madrid, "Comunidad de Madrid: vacantes, media anual de los trimestres")
    share_fig = go.Figure(
        go.Scatter(
            x=share["year"],
            y=share["share"],
            mode="lines+markers",
            line={"color": BLUE, "width": 2},
            marker={"size": 8},
            hovertemplate="%{x}: %{y:.1f} % de las vacantes de España<extra></extra>",
        )
    )
    _layout(share_fig, "Peso de Madrid en las vacantes de España", 320)
    share_fig.update_yaxes(ticksuffix=" %")

    by_region = regions[regions["region"] != analysis.INE_TOTAL]
    growth = analysis.last_year_growth(by_region, "region", "vacancies")
    start, end = growth.attrs["period"]
    growth_fig = _growth_bars(
        growth,
        "region",
        {},
        [analysis.INE_MADRID],
        f"Comunidades: vacantes de {_quarter_label(start)} a {_quarter_label(end)} frente a los "
        "4 trimestres anteriores",
    )

    two = regions[regions["region"].isin([analysis.INE_MADRID, analysis.INE_TOTAL])]
    profile = analysis.quarter_profile(two, "region", "vacancies", since=2014)
    season = go.Figure()
    for name, color, label in (
        (analysis.INE_MADRID, BLUE, "Madrid"),
        (analysis.INE_TOTAL, ORANGE, "España"),
    ):
        data = profile[profile["region"] == name]
        season.add_trace(
            go.Bar(
                x=[f"T{q}" for q in data["quarter"]],
                y=data["vs_year"],
                name=label,
                marker={"color": color},
                text=[_signed(v) for v in data["vs_year"]],
                textposition="outside",
                hovertemplate=f"{label} %{{x}}: %{{y:+.1f}} %<extra></extra>",
            )
        )
    _layout(season, "Estacionalidad por trimestre: Madrid frente a España (2014 en adelante)", 340)
    season.update_layout(
        barmode="group",
        bargap=0.3,
        bargroupgap=0.08,
        legend={"orientation": "h", "y": 1.12, "x": 1, "xanchor": "right"},
    )
    season.update_yaxes(ticksuffix=" %", zeroline=True)

    short = {name: name.split(";")[0].split(",")[0] for name in sectors["sector"].unique()}
    short["Suministro de energía eléctrica, gas, vapor y aire acondicionado"] = "Energía"
    short["Actividades profesionales, científicas y técnicas"] = "Act. profesionales y científicas"
    short["Actividades financieras y de seguros"] = "Finanzas y seguros"
    short["Actividades sanitarias y de servicios sociales"] = "Sanidad y servicios sociales"
    by_sector = sectors[~sectors["sector"].str.startswith("Industria, construcción y servicios")]
    annual = analysis.annual_mean(by_sector, "sector", "vacancies")
    multiples = _small_multiples(
        annual,
        "sector",
        "vacancies",
        analysis.INE_FOCUS,
        short,
        "Vacantes en tus sectores (INE), media anual",
        "Vacantes",
    )
    last = share.iloc[-1]
    madrid_growth = growth.set_index("region")["growth"].get(analysis.INE_MADRID)
    madrid_profile = profile[profile["region"] == analysis.INE_MADRID].set_index("quarter")
    findings = [
        f"En {int(last['year'])} Madrid tuvo de media {_fmt(last['region'])} vacantes por "
        f"trimestre, el <b>{_fmt(last['share'], 1)} %</b> de España.",
        f"Último año ({_quarter_label(start)} a {_quarter_label(end)}): Madrid "
        f"{_signed(madrid_growth) if madrid_growth is not None else 'sin dato'} frente a los "
        "4 trimestres anteriores.",
        f"En Madrid el trimestre con más vacantes es el <b>T{madrid_profile['vs_year'].idxmax()}</b>"
        f" y el más flojo el T{madrid_profile['vs_year'].idxmin()}.",
        "El INE no cruza comunidad y sector: los sectores son de España entera.",
    ]
    return [madrid, share_fig, growth_fig, season, multiples], findings


# Sequential blue ramp (palette steps 100 -> 650) for shares and ordered bands
SEQUENTIAL = [
    [0.0, "#f4f8fe"],
    [0.15, "#cce3fd"],
    [0.4, "#84b9f3"],
    [0.7, "#2370cd"],
    [1.0, "#0f4a96"],
]
BAND_COLORS = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#0f4a96"]

SENIORITY_ORDER = ["principal", "lead", "senior", "medio", "junior", enrichment.NOT_STATED]
SENIORITY_NAMES = {
    "principal": "Principal / Staff",
    "lead": "Lead / Head / Manager",
    "senior": "Senior",
    "medio": "Medio",
    "junior": "Junior",
    enrichment.NOT_STATED: "Desconocido",
}
# Below this number of ads in Madrid, the page warns that the area has little data
LOW_AREA_ADS = 100

# Skill that names the area of cybersecurity itself
CYBER_SKILL = "Ciberseguridad"

# The roles that are not about data go last, although the dictionary checks one of them first
_OTHER_PROFILES = ["business analyst", "gestión de proyectos", enrichment.CYBER_ROLE]
ROLE_ORDER = [
    *(term.name for term in enrichment.ROLES if term.name not in _OTHER_PROFILES),
    *_OTHER_PROFILES,
    enrichment.OTHER_ROLE,
]


def _counter(title: str, used: int, total: int, criterion: str) -> str:
    """Chart title with the counter of the ads used, on a second line."""
    return f"{title}<br><sup>n = {_fmt(used)} de {_fmt(total)} ofertas · {criterion}</sup>"


def _bar_counts(counts: pd.Series, title: str, height: int = 320) -> go.Figure:
    """Horizontal bars of counts, largest first."""
    fig = go.Figure(
        go.Bar(
            x=counts.to_numpy(),
            y=[str(i) for i in counts.index],
            orientation="h",
            marker={"color": BLUE},
            text=counts.to_numpy(),
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{y}: %{x} ofertas<extra></extra>",
        )
    )
    _layout(fig, title, height)
    fig.update_layout(margin={"t": 70})
    fig.update_yaxes(autorange="reversed")
    return fig


def _sector_bars(sectors: pd.DataFrame, total: int) -> go.Figure:
    """Vertical bars of the ads of each sector, largest first.

    The unclassified companies are only counted in the title: they are nearly half of the ads
    and their bar would flatten the rest.

    Args:
        sectors: ``analysis.sector_ranking``.
        total: Ads before leaving out those without a company name.
    """
    known = sectors[sectors["sector"] != companies.NOT_CLASSIFIED]
    used = int(known["ads"].sum())
    unclassified = int(sectors["ads"].sum()) - used
    fig = go.Figure(
        go.Bar(
            x=known["sector"],
            y=known["ads"],
            marker={"color": BLUE},
            text=known["ads"],
            textposition="outside",
            cliponaxis=False,
            customdata=(known["ads"] / max(used, 1) * 100).round(0),
            hovertemplate="%{x}: %{y} ofertas (%{customdata:.0f} %)<extra></extra>",
        )
    )
    title = _counter(
        "Ofertas por sector de la empresa",
        used,
        total,
        f"con sector conocido (faltan {_fmt(unclassified)} de empresas sin clasificar y "
        f"{_fmt(total - used - unclassified)} que no dicen la empresa)",
    )
    _layout(fig, title, 420)
    fig.update_layout(margin={"t": 70, "b": 130})
    fig.update_xaxes(tickangle=-40)
    return fig


def _two_bars(
    values: pd.Series, flag: pd.Series, names: tuple[str, str], title: str, top: int | None = None
) -> go.Figure:
    """Two bars per value: % of the ads that have it, in two groups of ads.

    Args:
        values: List of values of each ad.
        flag: Mask of the ads of the first group.
        names: Names of the groups for the legend, which adds their number of ads.
        title: Title of the chart.
        top: Show only the values in most ads.

    Returns:
        The figure. A group without ads has no bars.
    """
    table, *sizes = analysis.share_by_flag(values, flag, top)
    fig = go.Figure()
    for column, name, size, color in zip(("yes", "no"), names, sizes, (ORANGE, BLUE), strict=True):
        if not size:
            continue
        fig.add_trace(
            go.Bar(
                x=table[column],
                y=list(table.index),
                orientation="h",
                name=f"{name} (n={_fmt(size)})",
                marker={"color": color},
                customdata=table[f"n_{column}"],
                # The number of ads too: many of the shares come from two or three
                texttemplate="%{x:.0f} % (%{customdata})",
                textposition="outside",
                cliponaxis=False,
                hovertemplate=(
                    f"%{{y}} · {html.escape(name)}: %{{x:.0f}} % (%{{customdata}} de {_fmt(size)})"
                    "<extra></extra>"
                ),
            )
        )
    _layout(fig, title, 44 * len(table) + 150)
    fig.update_layout(
        barmode="group",
        showlegend=True,  # plotly hides it if there is a single group
        bargap=0.3,
        margin={"l": 210, "r": 70, "t": 100},
        legend={"orientation": "h", "y": 1, "yanchor": "bottom", "x": 0},
    )
    fig.update_xaxes(ticksuffix=" %", rangemode="tozero")
    fig.update_yaxes(autorange="reversed", showgrid=False)
    return fig


# Skills of each chart: more would not be readable
TOP_SKILLS = 12

# "IA" alone says little (it is in most of the titles): apart from its family, or that one would
# look the same in every group
GENERIC_AI = "IA"
SENIOR_LEVELS = ("principal", "lead", "senior")
SKILLS_BLOCK = "Skills: con gestión y sin gestión"
SKILLS_NOTE = (
    "<p class='source'><b>Con gestión</b>: la oferta menciona alguna skill de «Gestión y "
    "estrategia» (stakeholders, valor de negocio, liderazgo de equipos, trabajo transversal, "
    "mentoring o roadmap) o es de nivel lead (lead, head, manager, director, responsable). "
    "<b>Sin gestión</b>: el resto, también si el extracto no llega a decirlo. Entre "
    "paréntesis, el número de ofertas: con pocas, una sola mueve varios puntos.</p>"
)


def _skill_charts(ads: pd.DataFrame) -> list[go.Figure]:
    """Skills asked with and without management, and those of management by level."""
    family = {skill.name: skill.family for skill in skills.load()}
    management = skills.by_family([skills.MANAGEMENT])
    gen_ai = skills.by_family([skills.GEN_AI])
    total = len(ads)
    # Every chart of what is asked has the same ads, so that their bars can be compared
    asked = ads["skills"].map(lambda names: [n for n in names if n not in management])
    data = ads[asked.str.len() > 0]
    asked = asked[data.index]
    flag = analysis.with_management(data, management)
    groups = ("Con gestión", "Sin gestión")
    with_management = int(flag.sum())
    if with_management < analysis.LOW_SAMPLE_ADS:
        # Shares of two or three ads would look like a result: all of them together
        flag = pd.Series(False, index=flag.index)
        groups = ("", f"Todas: solo {with_management} con gestión, muy pocas para comparar")
    used = "con alguna skill técnica o de IA generativa"

    def _family(name: str) -> str:
        return "IA (mención genérica)" if name == GENERIC_AI else family.get(name, "Otras")

    figs = []
    if len(data):
        technical = asked.map(lambda names: [n for n in names if n not in gen_ai])
        figs = [
            _two_bars(
                asked.map(lambda names: [_family(n) for n in names]), flag, groups,
                _counter(
                    "Qué familias de skills se piden (% de ofertas)", len(data), total, used
                ),
            ),
            _two_bars(
                technical, flag, groups,
                _counter(
                    f"Detalle: las {TOP_SKILLS} skills técnicas más pedidas (% de ofertas)",
                    len(data), total, used,
                ),
                TOP_SKILLS,
            ),
        ]  # fmt: skip
        in_ai = asked.map(lambda names: [n for n in names if n in gen_ai])
        mentions = int((in_ai.str.len() > 0).sum())
        if mentions >= analysis.MIN_SKILL_ADS:
            figs.append(
                _two_bars(
                    in_ai, flag, groups,
                    _counter(
                        "Qué se pide de IA generativa (% de ofertas)", len(data), total,
                        f"{used}; {_fmt(mentions)} mencionan la IA generativa",
                    ),
                    TOP_SKILLS,
                )
            )  # fmt: skip
    in_management = ads["skills"].map(lambda names: [n for n in names if n in management])
    mentions = int((in_management.str.len() > 0).sum())
    if mentions >= analysis.MIN_SKILL_ADS:
        figs.append(
            _two_bars(
                in_management.map(lambda names: ["Alguna de ellas", *names] if names else []),
                ads["seniority"].isin(SENIOR_LEVELS),
                ("Senior, lead o principal", "Resto, también sin nivel conocido"),
                _counter(
                    "Skills de gestión y estrategia por nivel (% de ofertas)", total, total,
                    f"todas; {_fmt(mentions)} mencionan alguna",
                ),
            )
        )  # fmt: skip
    return figs


def _share_heatmap(
    share: pd.DataFrame, per_group: pd.Series, title: str, labels: dict[str, str] | None = None
) -> go.Figure:
    """Heatmap group x skill with the % of ads that mention each skill."""
    labels = labels or {}
    rows = [f"{labels.get(g, g)} (n={int(per_group[g])})" for g in share.index]
    text = share.map(lambda v: f"{v:.0f}").to_numpy()
    fig = go.Figure(
        go.Heatmap(
            z=share.to_numpy(),
            x=list(share.columns),
            y=rows,
            zmin=0,
            zmax=100,
            colorscale=SEQUENTIAL,
            xgap=2,
            ygap=2,
            text=text,
            texttemplate="%{text}",
            textfont={"size": 11},
            colorbar={"title": "% ofertas", "ticksuffix": " %", "thickness": 12},
            hovertemplate="%{y}<br>%{x}: %{z:.0f} % de las ofertas<extra></extra>",
        )
    )
    _layout(fig, title, 36 * len(rows) + 190)
    fig.update_layout(margin={"t": 70, "b": 90})
    fig.update_xaxes(tickangle=-40)
    fig.update_yaxes(autorange="reversed", gridcolor="white")
    return fig


# Vertical offsets of the dots of a box, cycled, so that equal salaries do not hide each other
JITTER = (0.0, -0.2, 0.2, -0.1, 0.1, -0.28, 0.28)

# Name, color and low sample color of each salary measure, from light to dark
SALARY_STYLE: dict[str, tuple[str, str, str]] = {
    "salary_min": ("Mínimo", "#6aabf1", "#b5b5b5"),
    "salary_annual": ("Punto medio", "#257de0", "#959595"),
    "salary_max": ("Máximo", "#0f4a96", "#757575"),
}


def _salary_boxes(
    ads: pd.DataFrame,
    column: str,
    groups: list[str] | None = None,
    measures: tuple[str, ...] = analysis.SALARY_MEASURES,
) -> tuple[go.Figure, int]:
    """Spread of the salaries of each group: a box per measure and a dot per ad.

    The box goes from P25 to P75 and the whiskers to the real extremes. The dots show what a box
    hides with so few ads, such as two separate clusters. Groups with a low sample are gray with
    hollow dots, those with very few ads only have the dots, and those with none are empty.

    Args:
        ads: Enriched ads.
        column: Column to group by.
        groups: Groups to show (see ``analysis.salary_distribution``).
        measures: Salary columns to draw, from top to bottom.

    Returns:
        The figure, still without its title, and the number of ads used, which goes in it.
    """
    # Sorted by what is drawn when there is a single measure
    sort_by = measures[0] if len(measures) == 1 else "salary_annual"
    table, stats, used = analysis.salary_distribution(ads, column, groups, sort_by=sort_by)
    data = ads[ads["salary_annual"].notna()].explode(column)
    # Vertical positions: one slot per measure and a gap of one slot between groups
    step = len(measures) + 1 if len(measures) > 1 else 1
    fig = go.Figure()
    for row, (group, n) in enumerate(zip(table["group"], table["n"], strict=True)):
        low_sample = n < analysis.LOW_SAMPLE_ADS
        group_ads = data[data[column] == group]
        for slot, measure in enumerate(measures):
            name, normal, muted = SALARY_STYLE[measure]
            color = muted if low_sample else normal
            y = row * step + slot
            box = stats[(stats["group"] == group) & (stats["measure"] == measure)]
            for _, b in box.iterrows():
                fig.add_trace(
                    go.Box(
                        y=[y], q1=[b["q1"]], median=[b["median"]], q3=[b["q3"]],
                        lowerfence=[b["low"]], upperfence=[b["high"]],
                        orientation="h", width=0.72, showlegend=False, hoverinfo="skip",
                        line={"color": color, "width": 1.5},
                        fillcolor=_rgba(color, 0.22),
                    )
                )  # fmt: skip
                fig.add_trace(
                    go.Scatter(
                        x=[b["median"]], y=[y], mode="markers", showlegend=False,
                        marker={"symbol": "line-ns", "size": 15,
                                "line": {"width": 4, "color": color}},
                        hovertemplate=(
                            f"<b>{html.escape(group)} · {name}</b> (n={n})<br>"
                            f"Mediana: {_fmt(b['median'])} €<br>"
                            f"P25-P75: {_fmt(b['q1'])} - {_fmt(b['q3'])} €<br>"
                            f"Extremos: {_fmt(b['low'])} - {_fmt(b['high'])} €<extra></extra>"
                        ),
                    )
                )  # fmt: skip
            # Fixed spread, not random, so that the chart does not change between builds
            points = group_ads.sort_values(measure)
            offsets = [JITTER[i % len(JITTER)] for i in range(len(points))]
            fig.add_trace(
                go.Scatter(
                    x=points[measure],
                    y=[y + offset for offset in offsets],
                    mode="markers",
                    showlegend=False,
                    marker={
                        "size": 6,
                        "color": color,
                        "opacity": 0.75,
                        "symbol": "circle-open" if low_sample else "circle",
                    },
                    customdata=[_ad_hover(ad) for _, ad in points.iterrows()],
                    hovertemplate=f"%{{customdata}}<br>{name}: %{{x:,.0f}} €<extra></extra>",
                )
            )
    # Legend entries of their own: the traces above change color with the sample
    keys = [(SALARY_STYLE[m][0], SALARY_STYLE[m][1], "circle") for m in measures]
    keys.append((f"Muestra baja (menos de {analysis.LOW_SAMPLE_ADS})", "#959595", "circle-open"))
    for label, color, symbol in keys:
        fig.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="markers",
                name=label,
                marker={"color": color, "size": 10, "symbol": symbol},
            )
        )
    rows = len(table) * step
    _layout(fig, "", max(280, (19 if len(measures) > 1 else 32) * rows + 170))
    fig.update_layout(
        margin={"t": 90},
        legend={
            "orientation": "h", "y": 1, "yanchor": "bottom", "x": 1, "xanchor": "right",
            "itemclick": False, "itemdoubleclick": False,
        },
    )  # fmt: skip
    middle = (len(measures) - 1) / 2
    fig.update_yaxes(
        tickvals=[row * step + middle for row in range(len(table))],
        ticktext=[f"{g} (n={n})" for g, n in zip(table["group"], table["n"], strict=True)],
        range=[rows - (1 if len(measures) > 1 else 0.5), -1 if len(measures) > 1 else -0.5],
        zeroline=False,
        showgrid=len(measures) == 1,
    )
    fig.update_xaxes(
        title_text="Salario bruto anual (€)", showgrid=True, gridcolor=GRAY_LIGHT, tickformat=",.0f"
    )
    return fig, used


def _rgba(color: str, alpha: float) -> str:
    """Translucent version of a ``#rrggbb`` color."""
    red, green, blue = (int(color[i : i + 2], 16) for i in (1, 3, 5))
    return f"rgba({red},{green},{blue},{alpha})"


def _ad_hover(ad: pd.Series) -> str:
    """Title and company of an ad for the tooltip of its dot."""
    company = "empresa sin indicar" if pd.isna(ad["company"]) else str(ad["company"])
    return f"{html.escape(str(ad['title'])[:70])}<br>{html.escape(company)}"


def _band_bars(
    share: pd.DataFrame, bands: list[str], title: str, labels: dict[str, str] | None = None
) -> go.Figure:
    """100 % stacked horizontal bars of ordered bands, one bar per group."""
    labels = labels or {}
    rows = [
        f"{labels.get(g, g)} (n={int(n)})" for g, n in zip(share.index, share["n"], strict=True)
    ]
    fig = go.Figure()
    for band_label, color in zip(bands, BAND_COLORS, strict=False):
        fig.add_trace(
            go.Bar(
                x=share[band_label],
                y=rows,
                orientation="h",
                name=band_label,
                marker={"color": color, "line": {"color": "white", "width": 2}},
                hovertemplate=f"%{{y}}<br>{band_label}: %{{x:.0f}} %<extra></extra>",
            )
        )
    _layout(fig, title, max(240, 50 * len(rows) + 150))
    fig.update_layout(
        barmode="stack",
        margin={"t": 70},
        legend={"orientation": "h", "y": -0.2, "traceorder": "normal"},
    )
    fig.update_xaxes(ticksuffix=" %", range=[0, 100])
    return fig


def _salary_cell(row: pd.Series) -> str:
    """Salary as published, with its band or its euros."""
    if pd.isna(row["salary"]):
        return ""
    if isinstance(row.get("salary_eur"), str):
        return html.escape(f"{row['salary_eur']} ({row['salary']})")
    parsed = "" if pd.isna(row["salary_annual"]) else f" ({row['salary_band']})"
    return html.escape(str(row["salary"])) + parsed


def _salary_filter(row: pd.Series) -> str:
    """Filter by band: nearly every published salary is different."""
    if pd.isna(row["salary"]):
        return ""
    if currency.foreign_currency(row["salary"]):
        return "otra moneda"
    unparsed = pd.isna(row["salary_annual"])
    return html.escape("sin banda" if unparsed else str(row["salary_band"]))


def _day(value: object) -> str:
    """Date as ``YYYY-MM-DD``, empty if missing."""
    return "" if pd.isna(value) else pd.Timestamp(str(value)).strftime("%Y-%m-%d")


# Mark of the ads of training AI, for the script that hides them
AI_ROW = " class='ai'"
BOTH_TAG = "ciber + datos"


def _company_cell(row: pd.Series) -> str:
    """Company, with a tag if it looks for experts to train AI (the filter ignores the tag)."""
    if pd.isna(row["company"]):
        return "<td></td>"
    name = html.escape(str(row["company"]))
    if not row.get("ai_training", False):
        return f"<td>{name}</td>"
    return f"<td data-v='{name}'>{name} <span class='tag'>Entrenar IA</span></td>"


def _hide_ai_box(ads: pd.DataFrame) -> str:
    """Box that hides the ads of training AI, or nothing if there are none.

    It is in every section with lists of ads, and all of them change together. It only shows with
    JavaScript, which does the hiding (``table_filters.py``).
    """
    count = int(ads["ai_training"].sum())
    if not count:
        return ""
    return (
        "<label class='hide-ai' hidden><input type='checkbox' checked autocomplete='off'> "
        f"Ocultar las {_fmt(count)} ofertas de empresas que buscan expertos para entrenar IA: "
        "casi todas son encargos sueltos en remoto</label>"
    )


def _role_cell(row: pd.Series) -> str:
    """Role of an ad, with a tag, also in the filter, if it joins cybersecurity and data."""
    role = html.escape(str(row["role"]))
    if not row.get("cyber_data", False):
        return f"<td>{role}</td>"
    return f"<td data-v='{role}|{BOTH_TAG}'>{role} <span class='tag'>{BOTH_TAG}</span></td>"


def _ads_table(ads: pd.DataFrame, with_level: bool = False) -> str:
    """Table of ads with links, in the order given.

    Args:
        ads: Enriched ads with ``sector`` and ``area``.
        with_level: Add the column of the level, for a table that mixes them.
    """
    rows = "".join(
        f"<tr{AI_ROW if r.get('ai_training', False) else ''}>"
        f"<td class='day'>{_day(r['updated'])}</td>"
        f"<td><a href='{html.escape(str(r['link']))}' target='_blank' rel='noopener'>"
        f"{html.escape(str(r['title']))}</a></td>"
        f"{_company_cell(r)}"
        f"<td>{'' if pd.isna(r['company']) else html.escape(str(r['sector']))}</td>"
        f"<td title='{'' if pd.isna(r['location']) else html.escape(str(r['location']))}'>"
        f"{html.escape(str(r['area']))}</td>"
        f"{_role_cell(r)}"
        f"<td>{html.escape(str(r['ai_kind']))}</td>"
        f"<td>{html.escape(str(r['career']))}</td>"
        + (f"<td>{SENIORITY_NAMES[r['seniority']].split(' / ')[0]}</td>" if with_level else "")
        + f"<td data-v='{html.escape('|'.join(r['skills']))}'>"
        f"{html.escape(', '.join(r['skills']))}</td>"
        f"<td data-v='{_salary_filter(r)}'>{_salary_cell(r)}</td>"
        "</tr>"
        for _, r in ads.iterrows()
    )
    return (
        "<table class='ads'><thead><tr><th>Fecha</th><th>Puesto</th><th>Empresa</th>"
        "<th>Sector</th><th>Ubicación</th><th>Rol</th><th>Tipo de IA</th><th>Camino</th>"
        + ("<th>Nivel</th>" if with_level else "")
        + "<th>Skills</th><th>Salario</th></tr></thead><tbody>"
        + rows
        + "</tbody></table>"
    )


def prepare_ads(ads: pd.DataFrame, company_table: pd.DataFrame | None = None) -> pd.DataFrame:
    """Add to the saved ads every derived column that the charts need.

    Args:
        ads: Saved snapshots; the text columns are derived here (``enrichment.enrich``).
        company_table: ``reference/companies.csv`` (``companies.load``), to unify the company
            names and add their sector; without it every sector is unclassified.

    Returns:
        The enriched ads, with ``sector``, ``area``, ``ai_training`` and
        ``career``.
    """
    if company_table is None:
        company_table = pd.DataFrame(columns=companies.COLUMNS)
    classified = companies.add_sector(enrichment.enrich(ads), company_table)
    return careers.add_path(ai_training.add_flag(remote.add_area(classified)))


# Sectors of the table of industry and environment, a choice of the user
INDUSTRY_SECTORS = ("Energía y utilities", "Industria y automoción", companies.SUSTAINABILITY)


def _industry_table(listed: pd.DataFrame) -> str:
    """Table of the ads of the industrial and environmental companies, with every level.

    Args:
        listed: Ads of the lists, from the latest to the oldest.
    """
    ads = listed[listed["sector"].isin(INDUSTRY_SECTORS)]
    if ads.empty:
        return ""
    madrid = int((ads["area"] == remote.MADRID).sum())
    return (
        "<details class='level favs' open><summary>Industria y medioambiente "
        f"<span>{_fmt(len(ads))} ofertas de cualquier nivel: {_fmt(madrid)} de Madrid y "
        f"{_fmt(len(ads) - madrid)} remotas del resto de España</span></summary>"
        f"<p class='source inside'>Empresas de {', '.join(INDUSTRY_SECTORS[:-1])} y "
        f"{INDUSTRY_SECTORS[-1]}. Estas ofertas salen también en la tabla de su nivel. No están las "
        "que publica una consultora de selección para un cliente de estos sectores.</p>"
        f"<div class='tablewrap fit10'>{_ads_table(ads, with_level=True)}</div></details>"
    )


def jooble_section(
    every_ad: pd.DataFrame, area: areas.Area
) -> tuple[list[tuple[str, list[go.Figure]]], list[str], dict[str, str], go.Figure]:
    """Charts by block, findings and tables of the ads of an area.

    Args:
        every_ad: Ads of every area (:func:`prepare_ads`), with at least one of this area in
            Madrid.
        area: Area to describe.

    Returns:
        Blocks of (heading, charts), the key findings, the HTML tables by anchor (``sectores``,
        ``empresas``: companies ranked by target ads, and ``ofertas``: target ads, one table per
        level) and the chart of the sectors table.
    """
    # The charts and rankings describe the market of Madrid; the remote ads of the rest of Spain
    # are a filtered sample and would bias them, so they only go in the lists of ads
    ads = every_ad[(every_ad["area"] == remote.MADRID) & area.market(every_ad)]
    if area.about_cyber:
        # Nearly every ad has it, and those with no other skill say nothing about what they ask
        ads = ads.assign(skills=ads["skills"].map(lambda s: [x for x in s if x != CYBER_SKILL]))
    summary = analysis.jooble_summary(ads)
    total = len(ads)

    # Profile of the ads
    roles = ads["role"].value_counts().reindex(ROLE_ORDER, fill_value=0)
    if not area.about_cyber:
        roles = roles.drop(enrichment.CYBER_ROLE)
    role_fig = _bar_counts(roles, _counter("Ofertas por rol", total, total, "todas"))
    if area.single_role:
        levels = ads["seniority"].value_counts().reindex(SENIORITY_ORDER, fill_value=0)
        role_fig = _bar_counts(
            levels.rename(SENIORITY_NAMES),
            _counter("Ofertas por nivel", total, total, "todas"),
        )
    modes = ads.loc[ads["work_mode"] != enrichment.NOT_STATED, "work_mode"].value_counts()
    mode_fig = _bar_counts(
        modes,
        _counter("Modalidad", int(modes.sum()), total, "las que la mencionan"),
        260,
    )

    # Cross tables. Only the technical skills, with every one of generative AI as a single one: the
    # detail of the latter and those of management have their own charts
    gen_ai, management = (skills.by_family([f]) for f in (skills.GEN_AI, skills.MANAGEMENT))
    technical = ads.assign(
        skills=ads["skills"].map(
            lambda names: [n for n in names if n not in gen_ai and n not in management]
        )
    )
    with_ai = ads["skills"].map(lambda names: [skills.GEN_AI] if gen_ai.intersection(names) else [])
    crossed = technical.assign(skills=technical["skills"] + with_ai)
    criterion = f"con alguna skill técnica; las {TOP_SKILLS} más pedidas"
    share, per_group, used = analysis.skills_by_group(crossed, "role", ROLE_ORDER)
    role_skills = _share_heatmap(
        share.iloc[:, :TOP_SKILLS],
        per_group,
        _counter(
            "Rol vs skills: % de ofertas de cada rol que piden cada skill",
            used,
            total,
            criterion,
        ),
    )
    share, per_group, used = analysis.skills_by_group(crossed, "seniority", SENIORITY_ORDER)
    seniority_skills = _share_heatmap(
        share.iloc[:, :TOP_SKILLS],
        per_group,
        _counter(
            "Seniority vs skills: % de ofertas de cada nivel que piden cada skill",
            used,
            total,
            criterion,
        ),
        SENIORITY_NAMES,
    )
    # Neither those of generative AI nor of management: they have too few salaries
    skill_salary, used = _salary_boxes(technical, "skills")
    skill_salary.update_layout(
        title_text=_counter(
            "Skills técnicas vs salario: mínimo, punto medio y máximo de cada oferta",
            used,
            total,
            f"con salario anual y skill técnica; skills con {analysis.MIN_SALARY_ADS}+ salarios",
        )
    )
    bands = [label for label, _ in enrichment.SALARY_BANDS]
    share, used = analysis.band_distribution(ads, "work_mode", "salary_band", bands)
    mode_salary = _band_bars(
        share,
        bands,
        _counter(
            "Modalidad vs banda salarial (% de ofertas de cada modalidad)",
            used,
            total,
            "con modalidad y salario",
        ),
    )

    # Extra crosses for a Lead / Principal search: every group, so that the gaps are visible
    few = f"con menos de {analysis.MIN_SALARY_ADS}, solo los puntos"
    compared, group = ("Nivel", "seniority") if area.single_role else ("Rol", "role")
    named = ads.assign(seniority=ads["seniority"].map(SENIORITY_NAMES))
    order = [SENIORITY_NAMES[s] for s in SENIORITY_ORDER] if area.single_role else ROLE_ORDER
    if not area.about_cyber:
        order = [role for role in order if role != enrichment.CYBER_ROLE]
    role_salary, used = _salary_boxes(named, group, order)
    role_salary.update_layout(
        title_text=_counter(
            f"{compared} vs salario: mínimo, punto medio y máximo de cada oferta",
            used,
            total,
            f"con salario; {few}",
        )
    )
    # Unclassified companies are not a sector: leave them out of the comparison
    classified = ads[ads["sector"] != companies.NOT_CLASSIFIED]
    sector_salary, used = _salary_boxes(
        classified, "sector", sorted(classified["sector"].unique()), ("salary_max",)
    )
    sector_salary.update_layout(
        title_text=_counter(
            "Sector vs salario: máximo de cada oferta",
            used,
            total,
            f"con salario y empresa clasificada; {few}",
        )
    )
    month = ads.dropna(subset=["updated"]).groupby(ads["updated"].dt.to_period("M")).size()
    month_fig = go.Figure(
        go.Bar(
            x=[str(p) for p in month.index],
            y=month.to_numpy(),
            marker={"color": BLUE},
            hovertemplate="%{x}: %{y} ofertas<extra></extra>",
        )
    )
    _layout(month_fig, _counter("Mes de publicación", int(month.sum()), total, "con fecha"), 300)
    month_fig.update_layout(margin={"t": 70})

    blocks = [
        ("Perfil de las ofertas", [role_fig, mode_fig]),
        (SKILLS_BLOCK, _skill_charts(ads)),
        (
            "Cruces principales",
            [
                *([] if area.single_role else [role_skills]),
                *(seniority_skills, skill_salary, mode_salary),
            ],
        ),
        (
            "Más cruces: salario",
            [role_salary, sector_salary],
        ),
        ("Fecha de publicación", [month_fig]),
    ]

    # Rankings and lists: every target ad, whatever its level, since most titles do not state one
    ds = ads[area.target(ads)].sort_values("updated", ascending=False)
    jobs = area.jobs
    # Only the first synonym ("Lead"), so that the nine columns fit in one line
    level_heads = "".join(
        f"<th>{SENIORITY_NAMES[level].split(' / ')[0]}</th>" for level in SENIORITY_ORDER
    )

    def _level_cells(row: pd.Series) -> str:
        return "".join(f"<td>{int(row[level])}</td>" for level in SENIORITY_ORDER)

    # The user is not looking for junior jobs: they count in the charts but are not listed
    listed = every_ad[area.target(every_ad) & (every_ad["seniority"] != "junior")].sort_values(
        "updated", ascending=False
    )
    listed_madrid = int((listed["area"] == remote.MADRID).sum())
    # One table per level, ten ads in view and the rest scrolling; each can be folded
    ads_tables = (
        f"<p class='source'>Las {_fmt(len(listed))} ofertas de {jobs}, sin las junior: {_fmt(listed_madrid)} de "
        f"Madrid y {_fmt(len(listed) - listed_madrid)} remotas del resto de España, que solo aparecen "
        "aquí, no en las gráficas ni en las otras tablas. En la columna Ubicación, «con visitas» "
        "es que el texto menciona ir a la oficina de vez en cuando, y «sin confirmar», que la "
        "oferta es de una ciudad y solo cita el remoto de pasada. Van de la más reciente a la "
        "más antigua dentro de cada nivel. «Desconocido»: ni el título ni el extracto dicen el "
        "nivel. Se ven las 10 primeras de cada nivel; desliza para ver el resto. Pulsa en un "
        "nivel para plegarlo y en ▾ para filtrar por una columna (el salario, por banda). Los "
        "salarios en otra moneda salen convertidos a euros con el cambio del BCE del día de "
        "publicación (≈) y no cuentan en las gráficas de salario. Cada "
        "filtro afecta solo a su tabla.</p>" + _hide_ai_box(listed)
    )
    if area is areas.DATA:
        ads_tables += _industry_table(listed)
    for level in SENIORITY_ORDER:
        level_ads = listed[listed["seniority"] == level]
        if not level_ads.empty:
            ads_tables += (
                f"<details class='level' open><summary>{SENIORITY_NAMES[level]} "
                f"<span>{_fmt(len(level_ads))} ofertas</span></summary>"
                f"<div class='tablewrap fit10'>{_ads_table(level_ads)}</div></details>"
            )

    ranking = analysis.company_ranking(ds, SENIORITY_ORDER)
    company_rows = "".join(
        "<tr>"
        f"<td>{i}</td>"
        f"<td title='{html.escape(str(r['company']))}'>{html.escape(str(r['company']))}</td>"
        f"<td>{html.escape(str(r['sector']))}</td>"
        f"<td><b>{int(r['ads'])}</b></td>"
        f"{_level_cells(r)}"
        f"<td class='day'>{_day(r['last'])}</td>"
        "</tr>"
        for i, (_, r) in enumerate(ranking.iterrows(), start=1)
    )
    companies_table = (
        f"<p class='source'>{_fmt(len(ranking))} empresas con {_fmt(int(ranking['ads'].sum()))} "
        f"ofertas de {jobs}, de cualquier nivel (de {_fmt(len(ds))}; el resto no dice la "
        "empresa). Se ven las 10 primeras; desliza para ver el resto y pulsa en ▾ para filtrar.</p>"
        "<div class='tablewrap top10'><table><thead><tr><th>#</th><th>Empresa</th>"
        f"<th>Sector</th><th>Ofertas</th>{level_heads}<th>Última</th></tr></thead><tbody>"
        + company_rows
        + "</tbody></table></div>"
    )

    # Sectors of those companies (from reference/companies.csv)
    sectors = analysis.sector_ranking(ds, SENIORITY_ORDER, last=companies.NOT_CLASSIFIED)
    sector_rows = "".join(
        "<tr>"
        f"<td>{i}</td>"
        f"<td>{html.escape(str(r['sector']))}</td>"
        f"<td>{int(r['companies'])}</td>"
        f"<td><b>{int(r['ads'])}</b></td>"
        f"{_level_cells(r)}"
        "</tr>"
        for i, (_, r) in enumerate(sectors.iterrows(), start=1)
    )
    unclassified = sectors.loc[sectors["sector"] == companies.NOT_CLASSIFIED, "ads"].sum()
    sectors_table = (
        f"<p class='source'>Sector de la empresa que publica, en {_fmt(int(sectors['ads'].sum()))} "
        f"ofertas de {jobs}, de cualquier nivel; {_fmt(int(unclassified))} son de empresas "
        f"sin clasificar (última fila). En <b>{companies.RECRUITER}</b> el sector es el de la "
        "consultora de selección, no el del cliente final. Se clasifica con una lista de "
        "recruiters, la industria de la empresa en Wikidata y palabras clave del nombre; se "
        "corrige con <code>invoke sectors.add</code> o a mano en "
        "<code>reference/companies.csv</code>.</p>"
        "<div class='tablewrap top10'><table><thead><tr><th>#</th><th>Sector</th>"
        f"<th>Empresas</th><th>Ofertas</th>{level_heads}</tr></thead><tbody>"
        + sector_rows
        + "</tbody></table></div>"
    )

    def pct(value: object) -> str:
        return _fmt(int(str(value)) / total * 100, 0) + " %"

    no_level = _fmt(int((ds["seniority"] == enrichment.NOT_STATED).sum()))
    if area is areas.DATA:
        first = (
            f"{_fmt(total)} ofertas de datos guardadas de Madrid, {summary['data_scientist']} de "
            f"data scientist. De {jobs} hay {_fmt(len(ds))}, y {no_level} no dicen el nivel."
        )
    else:
        first = (
            f"{_fmt(total)} ofertas de {jobs} guardadas de Madrid, y {no_level} no dicen el nivel."
        )
    if total < LOW_AREA_ADS:
        first += " <b>Son muy pocas</b>: toma las gráficas como una lista de casos, no como una "
        first += "tendencia."
    findings = [
        first,
        f"Información disponible: skills en el {pct(summary['with_skills'])}, modalidad en el "
        f"{pct(summary['with_mode'])} y salario anual en el {pct(summary['with_salary'])} de "
        "las ofertas. «Sin dato» significa que el título y el extracto no lo mencionan, no que "
        "no exista.",
        f"Descargas del {summary['first']:%d-%m-%Y} al {summary['last']:%d-%m-%Y}, con ofertas "
        f"publicadas entre el {ads['updated'].min():%d-%m-%Y} y el "
        f"{ads['updated'].max():%d-%m-%Y}. Los cruces ganarán fiabilidad con cada "
        "<code>invoke collect.daily</code>: mira siempre su n.",
    ]
    tables = {"sectores": sectors_table, "empresas": companies_table, "ofertas": ads_tables}
    return blocks, findings, tables, _sector_bars(sectors, len(ds))


def taxonomy_legend() -> str:
    """HTML legend of the dictionaries that classify the ads (built from ``enrichment``)."""

    def rows(terms: Iterable[enrichment.Term]) -> str:
        return "".join(
            f"<tr><td><b>{html.escape(t.name)}</b></td><td>{html.escape(t.examples)}</td></tr>"
            for t in terms
        )

    skill_rows = "".join(
        f"<tr><td>{html.escape(s.family)}</td><td><b>{html.escape(s.name)}</b></td>"
        f"<td>{html.escape(', '.join(s.synonyms) or s.name)}</td></tr>"
        for s in skills.load()
    )

    def table(title: str, body: str, with_family: bool = False) -> str:
        head = "<th>Familia</th>" if with_family else ""
        return (
            f"<h3>{title}</h3><table><thead><tr>{head}<th>Valor</th><th>Sinónimos que lo "
            f"activan (ejemplos)</th></tr></thead><tbody>{body}</tbody></table>"
        )

    salary = ", ".join(label for label, _ in enrichment.SALARY_BANDS)
    experience = ", ".join(label for label, _ in enrichment.EXPERIENCE_BANDS)
    return (
        "<p>Cada oferta solo trae título y un extracto de unas 270 letras. Las columnas se "
        "deducen buscando sinónimos (en inglés y en español, sin tildes ni mayúsculas) y se "
        "unifican en un valor canónico. El <b>rol</b> sale del título, y el extracto solo corrige los engañosos; el "
        "<b>nivel</b>, del título y, si no lo dice, del extracto (solo senior, medio y junior "
        "junto al nombre del puesto); <b>modalidad, skills y experiencia</b>, del título y el "
        "extracto. Si nada coincide, "
        "el valor es «sin dato» (rol: «otros»). En rol, nivel y modalidad gana el primer "
        "valor de la tabla que coincida; una oferta puede tener varias skills.</p>"
        + table("Rol", rows(enrichment.ROLES))
        + table("Nivel (seniority)", rows(enrichment.SENIORITIES))
        + table("Modalidad", rows(enrichment.WORK_MODES))
        + table("Skills", skill_rows, with_family=True)
        + table(
            "Tipo de IA",
            "".join(
                f"<tr><td><b>{html.escape(name)}</b></td><td>{html.escape(meaning)}</td></tr>"
                for name, meaning in enrichment.AI_KINDS
            ),
        )
        + "<p>Las skills están en <code>reference/skills.csv</code>: añade las tuyas con "
        "<code>invoke skills.add</code>. Un asterisco vale por cualquier terminación.</p>"
        + "<h3>Salario y experiencia</h3><ul>"
        "<li><b>Salario</b>: bruto anual en euros, punto medio del rango publicado; el mensual "
        "se multiplica por 12 y los importes por día u hora, o en otra moneda, se descartan. "
        f"Bandas: {salary}.</li>"
        "<li><b>Experiencia</b>: los años mínimos que pide el texto («3+ años», «2-4 years»). "
        f"Bandas: {experience}.</li></ul>"
    )


# %% PAGE

CSS = """
body { font-family: system-ui, -apple-system, 'Segoe UI', sans-serif; margin: 0;
       background: #f9f9f9; color: #191919; }
main { max-width: 1180px; margin: 0 auto; padding: 24px 32px 64px; }
h1 { font-size: 26px; margin: 8px 0 4px; }
h2 { font-size: 20px; margin: 40px 0 4px; padding-top: 8px; border-top: 1px solid #e7e7e7; }
p, li { line-height: 1.5; }
.sub { color: #666666; margin: 0 0 16px; }
nav a { margin-right: 16px; color: #1b64be; text-decoration: none; }
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px;
         margin: 16px 0; }
.tile { background: #fff; border: 1px solid rgba(11,11,11,0.10); border-radius: 8px;
        padding: 14px 16px; }
.tile .label { color: #666666; font-size: 13px; }
.tile .value { font-size: 28px; font-weight: 600; margin: 4px 0; }
.tile .note { color: #666666; font-size: 12px; }
.findings { background: #fff; border-left: 3px solid #257de0; padding: 8px 16px;
            margin: 12px 0 16px; border-radius: 4px; }
.chart { background: #fff; border: 1px solid rgba(11,11,11,0.10); border-radius: 8px;
         padding: 8px; margin: 12px 0; }
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.grid2 .chart { margin: 0; }
.source { color: #666666; font-size: 13px; }
.warn { background: #fff8e6; border: 1px solid #f2d48a; border-radius: 6px; padding: 8px 12px; }
table { border-collapse: collapse; width: 100%; background: #fff; font-size: 13px; }
th, td { text-align: left; padding: 6px 8px; border-bottom: 1px solid #e7e7e7; }
th { color: #666666; font-weight: 600; position: sticky; top: 0; background: #fff; }
.tablewrap { max-height: 480px; overflow: auto; border: 1px solid rgba(11,11,11,0.10);
             border-radius: 8px; }
/* Header plus ten rows; the rest scroll inside the table */
.tablewrap.top10 { max-height: 310px; }
/* One line per row, or fewer than ten would fit */
.top10 th, .top10 td { white-space: nowrap; }
.top10 td { max-width: 180px; overflow: hidden; text-overflow: ellipsis; }
.day { white-space: nowrap; }
.level .tablewrap { border: 0; border-top: 1px solid #e7e7e7; border-radius: 0 0 8px 8px; }
.level { border: 1px solid rgba(11,11,11,0.10); border-radius: 8px; margin: 12px 0;
         background: #fff; }
.level summary { cursor: pointer; padding: 10px 12px; font-weight: 600; font-size: 16px; }
.source.inside { margin: 0; padding: 0 12px 10px; }
.level summary span { color: #666666; font-weight: 400; font-size: 13px; margin-left: 6px; }
/* Fixed widths so that the columns line up across the tables of each level */
.ads { table-layout: fixed; }
.ads th, .ads td { padding-left: 5px; padding-right: 5px; }
.ads th:nth-child(1) { width: 74px; } .ads th:nth-child(4) { width: 100px; } .ads th:nth-child(2) { width: 22%; }
.ads th:nth-child(5) { width: 84px; } .ads th:nth-child(6) { width: 90px; }
.ads th:nth-child(7) { width: 84px; } .ads th:nth-child(8) { width: 74px; }
/* The table that mixes levels has one more column */
.favs .ads th:nth-child(2) { width: 16%; }
.favs .ads th:nth-child(9) { width: 80px; }
.ads td { overflow-wrap: anywhere; }
.tag { display: inline-block; background: #eeeeee; color: #444444; border-radius: 4px;
       padding: 0 5px; font-size: 11px; white-space: nowrap; }
.hide-ai { display: block; font-size: 14px; margin: 12px 0; cursor: pointer; }
.hide-ai[hidden] { display: none; }
.areas { position: sticky; top: 0; z-index: 5; display: flex; flex-wrap: wrap; gap: 8px;
         background: #f9f9f9; padding: 10px 0; }
.areas[hidden] { display: none; }
.areas button { border: 1px solid #cccccc; border-radius: 8px; background: #fff; color: #191919;
                padding: 8px 14px; font: inherit; font-weight: 600; cursor: pointer; }
.areas button span { color: #666666; font-weight: 400; margin-left: 4px; }
.areas button[aria-pressed=true] { background: #1b64be; border-color: #1b64be; color: #fff; }
.areas button[aria-pressed=true] span { color: #fff; }
/* Not a .tablewrap: a comparison has nothing to filter */
.pathwrap { overflow-x: auto; border: 1px solid rgba(11,11,11,0.10); border-radius: 8px; }
.paths { table-layout: fixed; min-width: 640px; }
.paths td, .paths th { vertical-align: top; line-height: 1.5; }
.paths th:first-child { width: 130px; }
.paths thead th { color: #191919; font-size: 15px; position: static; }
.paths tbody th { position: static; }
.paths small { color: #666666; }
.area h2 { scroll-margin-top: 60px; }
.area-name { font-size: 23px; border-top: 0; margin-top: 16px; }
@media (max-width: 900px) { .grid2 { grid-template-columns: 1fr; } }
"""


# One area in view at a time. The charts are drawn with all of them visible, so they get the right size
AREAS_SCRIPT = """<script>
(function () {
  var bar = document.querySelector('.areas');
  var sections = Array.from(document.querySelectorAll('section.area'));
  function show(key) {
    sections.forEach(function (section) { section.hidden = section.id !== key; });
    bar.querySelectorAll('button').forEach(function (button) {
      button.setAttribute('aria-pressed', String(button.dataset.area === key));
    });
    // The charts and the tables measure themselves again, in case the window changed meanwhile
    window.dispatchEvent(new Event('resize'));
  }
  function fromHash() {  // a link to a section of an area opens that area
    var target = location.hash.length > 1 && document.getElementById(location.hash.slice(1));
    var section = target && target.closest('section.area');
    if (section) { show(section.id); target.scrollIntoView(); }
    return Boolean(section);
  }
  bar.hidden = false;
  bar.addEventListener('click', function (event) {
    var button = event.target.closest('button');
    if (!button) return;
    show(button.dataset.area);
    history.replaceState(null, '', '#' + button.dataset.area);
    if (bar.getBoundingClientRect().top <= 0) {
      document.getElementById(button.dataset.area).scrollIntoView();
    }
  });
  window.addEventListener('hashchange', fromHash);
  window.addEventListener('load', function () { if (!fromHash()) show(sections[0].id); });
})();
</script>"""


class _Page:
    """Accumulate the HTML of the page; plotly.js is embedded with the first chart only."""

    def __init__(self) -> None:
        self.parts: list[str] = []
        self._js_done = False

    def add(self, text: str) -> None:
        self.parts.append(text)

    def chart(self, fig: go.Figure) -> str:
        include = not self._js_done
        self._js_done = True
        body = fig.to_html(
            full_html=False,
            include_plotlyjs=include,
            config={"displaylogo": False, "responsive": True},
        )
        return f"<div class='chart'>{body}</div>"

    def charts(self, figs: list[go.Figure], pairs: Iterable[tuple[int, int]] = ()) -> None:
        """Add the charts, side by side for the index pairs given."""
        paired = {i for pair in pairs for i in pair}
        firsts = {a: b for a, b in pairs}
        for i, fig in enumerate(figs):
            if i in firsts:
                self.add(f"<div class='grid2'>{self.chart(fig)}{self.chart(figs[firsts[i]])}</div>")
            elif i not in paired:
                self.add(self.chart(fig))

    def findings(self, items: list[str]) -> None:
        self.add(
            "<div class='findings'><ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul></div>"
        )


def _tile(label: str, value: str, note: str) -> str:
    return (
        f"<div class='tile'><div class='label'>{label}</div><div class='value'>{value}</div>"
        f"<div class='note'>{note}</div></div>"
    )


def _open_page(page: _Page, title: str, subtitle: str, nav: list[tuple[str, str]]) -> None:
    """Add the document head, the title, the subtitle and the section links."""
    page.add(
        "<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>{title}</title><style>{CSS}</style></head><body><main>"
        f"<h1>{title}</h1><p class='sub'>{subtitle}</p>"
        "<nav>" + "".join(f"<a href='#{anchor}'>{text}</a>" for anchor, text in nav) + "</nav>"
    )


def _write(page: _Page, path: Path) -> Path:
    """Close the page and write it."""
    page.add("</main></body></html>")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(page.parts), encoding="utf-8")
    logger.info("Dashboard written to %s", path)
    return path


def build_history_dashboard(
    indeed: pd.DataFrame,
    eurostat: pd.DataFrame,
    ine_regions: pd.DataFrame,
    ine_sectors: pd.DataFrame,
    path: Path,
    today: date | None = None,
) -> Path:
    """Write the dashboard of the historical series (Indeed, Eurostat and INE).

    Args:
        indeed: Table of ``sources.indeed``.
        eurostat: Table of ``sources.eurostat``.
        ine_regions: Table of ``sources.ine`` by region (6064).
        ine_sectors: Table of ``sources.ine`` by sector (6048).
        path: Destination ``.html`` file.
        today: Build date shown in the page (default: today).

    Returns:
        The path written.
    """
    today = today or date.today()
    page = _Page()
    indeed_figs, indeed_findings = indeed_section(indeed)
    euro_figs, euro_findings = eurostat_section(eurostat)
    ine_figs, ine_findings = ine_section(ine_regions, ine_sectors)

    annual = analysis.indeed_annual(indeed)
    share = analysis.region_share(ine_regions)
    vac = analysis.eurostat_series(eurostat, "JOBVAC")
    tic = analysis.last_year_growth(
        vac[vac["sector"].isin(analysis.NACE_SECTIONS)], "sector", "value"
    ).set_index("sector")
    madrid_growth = analysis.last_year_growth(ine_regions, "region", "vacancies").set_index(
        "region"
    )
    last_q = ine_regions["date"].max()
    madrid_last = ine_regions[
        (ine_regions["region"] == analysis.INE_MADRID) & (ine_regions["date"] == last_q)
    ]["vacancies"].iloc[0]
    tiles = "".join(
        [
            _tile(
                "Índice Indeed " + str(int(annual.iloc[-1]["year"])),
                _fmt(annual.iloc[-1]["index"], 1),
                f"{_signed(annual.iloc[-1]['yoy'])} frente a {int(annual.iloc[-2]['year'])} "
                f"· hasta el {indeed['date'].max():%d-%m} · 1-feb-2020 = 100",
            ),
            _tile(
                "Vacantes en Madrid (INE)",
                _fmt(madrid_last),
                f"{_quarter_label(last_q)} · último año "
                f"{_signed(float(madrid_growth['growth'][analysis.INE_MADRID]))}",
            ),
            _tile(
                "Peso de Madrid en España",
                _fmt(share.iloc[-1]["share"], 1) + " %",
                f"Media de {int(share.iloc[-1]['year'])} (INE)",
            ),
            _tile(
                "Vacantes TIC (Eurostat)",
                _signed(float(tic["growth"]["J"])),
                "Últimos 4 trimestres frente a los 4 anteriores",
            ),
        ]
    )

    _open_page(
        page,
        "Mercado de vacantes: España y Madrid",
        f"Generado el {today:%d-%m-%Y} con <code>invoke collect.history</code>. Series "
        "temporales en media anual; estacionalidad por mes (Indeed) o por trimestre (INE), que "
        "es la máxima frecuencia que publican. Las ofertas de Jooble están en "
        f"<a href='{JOOBLE_NAME}.html'>su propio dashboard</a>.",
        [("indeed", "Indeed"), ("eurostat", "Eurostat"), ("ine", "INE")],
    )
    page.add(f"<div class='tiles'>{tiles}</div>")

    page.add(
        "<h2 id='indeed'>Indeed Hiring Lab: pulso diario de las ofertas en España</h2>"
        "<p class='source'>Índice de ofertas publicadas en Indeed, 1-feb-2020 = 100, España "
        "entera y sin sectores (Indeed no publica sectores para España). Licencia CC BY 4.0: "
        "Indeed Hiring Lab. Las ofertas nuevas sin desestacionalizar son lo más cercano a "
        "«cuándo se contrata».</p>"
    )
    page.findings(indeed_findings)
    page.charts(indeed_figs)

    page.add(
        "<h2 id='eurostat'>Eurostat: vacantes por sector en España</h2>"
        "<p class='source'>Encuesta de vacantes (<code>jvs_q_nace2</code>), trimestral, "
        "empresas de todos los tamaños, sin desestacionalizar. Una vacante es un puesto "
        "que la empresa busca cubrir con un candidato de fuera.</p>"
    )
    page.findings(euro_findings)
    page.charts(euro_figs, pairs=[(1, 2)])

    page.add(
        "<h2 id='ine'>INE: Madrid frente a España y vacantes por sector</h2>"
        "<p class='source'>Encuesta Trimestral de Coste Laboral (ETCL), tablas 6064 "
        "(comunidades) y 6048 (sectores). Desde 2013-T3; el año en curso solo cuenta en "
        "las series anuales cuando tiene los 4 trimestres.</p>"
    )
    page.findings(ine_findings)
    page.charts(ine_figs, pairs=[(0, 1)])
    return _write(page, path)


def _area(page: _Page, every_ad: pd.DataFrame, area: areas.Area) -> None:
    """Add the charts, the rankings and the lists of an area, in a section of its own."""
    page.add(
        f"<section class='area' id='{area.key}'><h2 class='area-name'>{area.name}</h2>"
        f"<p class='sub'>{area.definition}</p>"
    )
    if not (area.market(every_ad) & (every_ad["area"] == remote.MADRID)).any():
        page.add("<p class='warn'>Todavía no hay ofertas de Madrid de esta área.</p></section>")
        return
    blocks, findings, tables, sector_fig = jooble_section(every_ad, area)
    anchors = [f"{area.key}-{i}" for i in range(len(blocks))]
    links = [
        *([("caminos", "Caminos profesionales")] if area is areas.DATA else []),
        *zip(anchors, (title for title, _ in blocks), strict=True),
        (f"{area.key}-sectores", "Sectores"),
        (f"{area.key}-empresas", "Empresas"),
        (f"{area.key}-ofertas", "Ofertas por nivel"),
    ]
    page.add("<nav>" + "".join(f"<a href='#{a}'>{text}</a>" for a, text in links) + "</nav>")
    page.findings(findings)
    if area is areas.DATA:
        _careers(page, every_ad[area.target(every_ad)])
    for anchor, (title, figs) in zip(anchors, blocks, strict=True):
        page.add(f"<h2 id='{anchor}'>{title}</h2>")
        if title == SKILLS_BLOCK:
            page.add(SKILLS_NOTE)
        pairs = [(0, 1)] if title.startswith("Perfil") else []
        page.charts(figs, pairs=pairs)
    page.add(
        f"<h2 id='{area.key}-sectores'>Sectores con más ofertas de {area.jobs}</h2>"
        + page.chart(sector_fig)
        + tables["sectores"]
        + f"<h2 id='{area.key}-empresas'>Empresas con más ofertas de {area.jobs}</h2>"
        + tables["empresas"]
        + f"<h2 id='{area.key}-ofertas'>Ofertas de {area.jobs} por nivel</h2>"
        + tables["ofertas"]
        + "</section>"
    )


# Values in a cell of the comparison of the paths
TOP_IN_PATH = 5
TOP_PATH_SKILLS = 8


def _career_cells(vacancies: pd.DataFrame) -> list[tuple[str, str]]:
    """Figures of a career path, as (row, HTML of the cell).

    Args:
        vacancies: Those of the path (``careers.vacancies``), of Madrid and remote.
    """
    madrid = vacancies[vacancies["area"] == remote.MADRID]

    def counts(values: pd.Series, top: int = TOP_IN_PATH) -> str:
        """Each value with its number, or only the value if every one is a 1."""
        found = values.value_counts()
        text = ", ".join(
            f"{html.escape(str(name))} ({count})" if count > 1 else html.escape(str(name))
            for name, count in found.head(top).items()
        )
        rest = len(found) - top
        return (text or "—") + (f" <small>y {rest} más</small>" if rest > 0 else "")

    low = " <small>muy pocas</small>" if len(madrid) < analysis.LOW_SAMPLE_ADS else ""
    levels = madrid["seniority"].value_counts()
    paid = madrid["salary_annual"].dropna()
    salary = "Ninguna lo publica"
    if len(paid):
        salary = f"<b>{_fmt(paid.median())} €</b> <small>n={len(paid)}"
        if len(paid) > 1:
            salary += f"; de {_fmt(paid.min())} a {_fmt(paid.max())} €"
        salary += "; muestra baja</small>" if len(paid) < analysis.LOW_SAMPLE_ADS else "</small>"
    # "IA" says nothing here: nearly every ad has it
    asked = madrid["skills"].explode().dropna()
    return [
        (
            "Ofertas",
            f"<b>{len(madrid)}</b> de Madrid{low}<br>{len(vacancies) - len(madrid)} remotas del "
            "resto de España",
        ),
        (
            "Nivel",
            "<br>".join(
                f"{SENIORITY_NAMES[level].split(' / ')[0]}: {levels[level]}"
                for level in SENIORITY_ORDER
                if level in levels
            )
            or "—",
        ),
        ("Tipo de IA", counts(madrid["ai_kind"])),
        ("Salario mediano", salary),
        ("Skills más pedidas", counts(asked[asked != GENERIC_AI], TOP_PATH_SKILLS)),
        (
            "Sectores",
            counts(madrid.loc[madrid["sector"] != companies.NOT_CLASSIFIED, "sector"]),
        ),
        ("Empresas", counts(madrid["company"].dropna())),
    ]


def _career_charts(vacancies: pd.DataFrame) -> list[go.Figure]:
    """Families of skills and salary of each career path.

    Args:
        vacancies: Those of Madrid with a path (``careers.vacancies``).
    """
    family = {skill.name: skill.family for skill in skills.load()}
    total = len(vacancies)
    named = vacancies.assign(
        path=vacancies["path"].map({path.key: path.name for path in careers.PATHS}),
        # Without "IA": nearly every ad has it, and alone it says nothing about what they ask
        skills=vacancies["skills"].map(
            lambda names: sorted({family.get(n, "Otras") for n in names if n != GENERIC_AI})
        ),
    )
    order = [path.name for path in careers.PATHS]
    figs = []
    share, per_group, used = analysis.skills_by_group(named, "path", order, min_ads=1)
    if used:
        figs.append(
            _share_heatmap(
                share,
                per_group,
                _counter(
                    "Camino vs familias de skills: % de ofertas de cada camino que piden alguna",
                    used,
                    total,
                    "con alguna skill además de «IA»",
                ),
            )
        )
    salary, used = _salary_boxes(named, "path", order)
    if used:
        salary.update_layout(
            title_text=_counter(
                "Camino vs salario: mínimo, punto medio y máximo de cada oferta",
                used,
                total,
                f"con salario; con menos de {analysis.MIN_SALARY_ADS}, solo los puntos",
            )
        )
        figs.append(salary)
    return figs


def _careers(page: _Page, target: pd.DataFrame) -> None:
    """Add the section that compares the career paths, with the list of ads of each one.

    Args:
        page: Page to add it to.
        target: Target ads of data and AI, of Madrid and remote (:func:`prepare_ads`).
    """
    found = careers.vacancies(target)
    groups = [found[found["path"] == path.key] for path in careers.PATHS]
    columns = [dict(_career_cells(group)) for group in groups]
    rows = "".join(
        f"<tr><th>{name}</th>" + "".join(f"<td>{cells[name]}</td>" for cells in columns) + "</tr>"
        for name in columns[0]
    )
    unclear = found[
        (found["path"] == "")
        & (found["role"] == "data scientist")
        & (found["ai_kind"] == enrichment.AI_UNCLEAR)
        & (found["seniority"] == "senior")
    ]
    lists = "".join(
        f"<details class='level favs'><summary>{path.name} <span>{_fmt(len(group))} ofertas, de "
        "Madrid y remotas</span></summary>"
        f"<div class='tablewrap fit10'>{_ads_table(group, with_level=True)}</div></details>"
        for path, group in zip(careers.PATHS, groups, strict=True)
        if not group.empty
    )
    definitions = "".join(
        f"<li><b>{path.name}</b>: {html.escape(path.definition)}.</li>" for path in careers.PATHS
    )
    page.add(
        "<h2 id='caminos'>Caminos profesionales</h2>"
        "<p class='source'>Tres opciones para el siguiente paso, comparadas con las ofertas "
        "guardadas. Las cifras son de Madrid; las remotas solo se cuentan y salen en las listas. "
        "Cada oferta va a un solo camino, el primero que cumpla (arquitecto, líder de IA, líder de "
        "DS). No están las junior ni las de entrenar IA, y las copias de una oferta cuentan una vez, "
        "por eso los totales no coinciden con los de las otras tablas.</p>"
        f"<ul class='source'>{definitions}</ul>"
        "<div class='pathwrap'><table class='paths'><thead><tr><th></th>"
        + "".join(f"<th>{path.name}</th>" for path in careers.PATHS)
        + f"</tr></thead><tbody>{rows}</tbody></table></div>"
        f"<p class='source'>Se clasifica por el título y un extracto corto, así que alguna estará "
        f"mal colocada. Quedan fuera {len(unclear)} ofertas de data scientist senior, de Madrid y "
        "remotas, que no aclaran el tipo de IA. "
        "El salario es la mediana del punto medio de cada oferta. En las gráficas, que Líder de DS "
        "pida ML es en parte por cómo se define. El camino de cada oferta está también en la columna "
        "«Camino» de todas las listas.</p>"
    )
    page.charts(_career_charts(found[(found["path"] != "") & (found["area"] == remote.MADRID)]))
    page.add("<p class='source'>Pulsa en un camino para ver sus ofertas.</p>" + lists)


def _both_list(every_ad: pd.DataFrame) -> str:
    """Section with every ad of cybersecurity and data in one table.

    It closes the page, out of the areas, so that it is in view whichever area is chosen.
    """
    ads = every_ad[areas.BOTH.target(every_ad) & (every_ad["seniority"] != "junior")]
    ads = ads.sort_values("updated", ascending=False)
    head = "<h2 id='ciber-y-datos'>Ofertas de ciberseguridad relacionadas con datos</h2>"
    if ads.empty:
        return head + "<p class='source'>Todavía no hay ofertas que junten las dos áreas.</p>"
    madrid = int((ads["area"] == remote.MADRID).sum())
    return (
        head
        + f"<p class='source'>{areas.BOTH.definition} Aquí están todas juntas, sin las junior, "
        "de la más reciente a la más antigua. Se ven las 10 primeras; desliza para ver el resto y "
        "pulsa en ▾ para filtrar.</p>"
        + _hide_ai_box(ads)
        + "<details class='level favs' open><summary>Ciberseguridad + datos "
        f"<span>{_fmt(len(ads))} ofertas: {_fmt(madrid)} de Madrid y {_fmt(len(ads) - madrid)} "
        "remotas del resto de España</span></summary>"
        f"<div class='tablewrap fit10'>{_ads_table(ads, with_level=True)}</div></details>"
    )


def build_jooble_dashboard(
    ads: pd.DataFrame,
    path: Path,
    today: date | None = None,
    company_table: pd.DataFrame | None = None,
) -> Path:
    """Write the dashboard of the saved Jooble ads.

    Args:
        ads: Saved Jooble snapshots (``ads.load``); may be empty.
        company_table: Companies and sectors (``companies.load``); optional.
        path: Destination ``.html`` file.
        today: Build date shown in the page (default: today).

    Returns:
        The path written.
    """
    today = today or date.today()
    page = _Page()
    _open_page(
        page,
        "Tus ofertas: datos, IA y ciberseguridad en la Comunidad de Madrid",
        f"Generado el {today:%d-%m-%Y} con <code>invoke collect.daily</code>, con las ofertas "
        "guardadas de Jooble. El contexto del mercado está en "
        f"<a href='{HISTORY_NAME}.html'>el dashboard histórico</a>.",
        [("leyenda", "Cómo se clasifica"), ("ciber-y-datos", "Ofertas de ciberseguridad y datos")],
    )
    if ads.empty:
        page.add(
            "<p class='warn'>Todavía no hay ofertas guardadas: lanza "
            "<code>invoke collect.daily</code>.</p>"
        )
        return _write(page, path)
    page.add(
        "<p class='warn'>Datos incipientes: el histórico empieza con la primera descarga y "
        "cada gráfico indica cuántas ofertas usa (n). Rol, nivel, modalidad, skills y salario "
        "se deducen del texto: ver <a href='#leyenda'>cómo se clasifica</a>.</p>"
    )
    every_ad = prepare_ads(ads, company_table)
    counts = [
        int((area.target(every_ad) & (every_ad["area"] == remote.MADRID)).sum())
        for area in areas.AREAS
    ]
    # Buttons only make sense with JavaScript; without it, the areas go one after the other
    page.add(
        "<div class='areas' hidden role='group' aria-label='Área'>"
        + "".join(
            f"<button type='button' data-area='{area.key}'>{area.name} <span>{_fmt(count)}</span>"
            "</button>"
            for area, count in zip(areas.AREAS, counts, strict=True)
        )
        + "</div>"
    )
    for area in areas.AREAS:
        _area(page, every_ad, area)
    page.add(AREAS_SCRIPT)
    page.add(f"<h2 id='leyenda'>Cómo se clasifican las ofertas</h2>{taxonomy_legend()}")
    page.add(_both_list(every_ad))
    page.add(f"<style>{table_filters.CSS}</style>{table_filters.SCRIPT}")
    return _write(page, path)


def build_history(folder: Path | None = None) -> Path:
    """Build the historical dashboard from the data saved in ``data/raw``.

    Args:
        folder: Destination folder (default: ``dashboards/``).

    Returns:
        Path of the dashboard written.
    """
    folder = folder or DASHBOARDS_DIR
    return build_history_dashboard(
        indeed=pd.read_parquet(source_dir("indeed") / "job_postings_ES.parquet"),
        eurostat=pd.read_parquet(source_dir("eurostat") / "jvs_q_nace2_ES.parquet"),
        ine_regions=pd.read_parquet(source_dir("ine") / "vacancies_by_region.parquet"),
        ine_sectors=pd.read_parquet(source_dir("ine") / "vacancies_by_sector.parquet"),
        path=folder / f"{HISTORY_NAME}.html",
    )


def build_jooble(folder: Path | None = None) -> Path:
    """Build the Jooble dashboard from the saved snapshots.

    Args:
        folder: Destination folder (default: ``dashboards/``).

    Returns:
        Path of the dashboard written.
    """
    folder = folder or DASHBOARDS_DIR
    return build_jooble_dashboard(
        saved_ads.load(), folder / f"{JOOBLE_NAME}.html", company_table=companies.load()
    )


def build_all(folder: Path | None = None) -> list[Path]:
    """Build both dashboards.

    Args:
        folder: Destination folder (default: ``dashboards/``).

    Returns:
        Paths of the dashboards written.
    """
    return [build_history(folder), build_jooble(folder)]
