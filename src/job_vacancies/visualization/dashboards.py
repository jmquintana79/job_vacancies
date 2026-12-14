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

from job_vacancies import analysis
from job_vacancies.config import DASHBOARDS_DIR, source_dir
from job_vacancies.storage import load_snapshots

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


def jooble_section(ads: pd.DataFrame) -> tuple[list[go.Figure], list[str], str]:
    """Charts, findings and table of the saved Jooble ads (early data)."""
    summary = analysis.jooble_summary(ads)
    ds = ads[ads["is_data_scientist"]]
    order = ["principal", "lead", "senior", "unspecified", "junior"]
    names = {
        "principal": "Principal / Staff",
        "lead": "Lead / Head / Manager",
        "senior": "Senior",
        "unspecified": "Sin nivel en el título",
        "junior": "Junior",
    }
    counts = ds["seniority"].value_counts().reindex(order, fill_value=0)
    seniority = go.Figure(
        go.Bar(
            x=counts.to_numpy(),
            y=[names[s] for s in counts.index],
            orientation="h",
            marker={"color": BLUE},
            text=counts.to_numpy(),
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{y}: %{x} ofertas<extra></extra>",
        )
    )
    _layout(seniority, "Ofertas de data scientist por nivel (según el título)", 300)
    seniority.update_yaxes(autorange="reversed")

    companies = ads["company"].value_counts().head(15).sort_values()
    company_fig = go.Figure(
        go.Bar(
            x=companies.to_numpy(),
            y=companies.index,
            orientation="h",
            marker={"color": BLUE},
            text=companies.to_numpy(),
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{y}: %{x} ofertas<extra></extra>",
        )
    )
    _layout(company_fig, "Empresas con más ofertas de datos (todas las búsquedas)", 480)

    month = ads.dropna(subset=["updated"]).groupby(ads["updated"].dt.to_period("M")).size()
    month_fig = go.Figure(
        go.Bar(
            x=[str(p) for p in month.index],
            y=month.to_numpy(),
            marker={"color": BLUE},
            hovertemplate="%{x}: %{y} ofertas<extra></extra>",
        )
    )
    _layout(month_fig, "Mes de publicación de las ofertas guardadas", 300)

    senior = ds[ds["seniority"].isin(["principal", "lead", "senior"])].sort_values(
        "updated", ascending=False
    )
    rows = "".join(
        "<tr>"
        f"<td>{'' if pd.isna(r.updated) else f'{r.updated:%Y-%m-%d}'}</td>"
        f"<td><a href='{html.escape(str(r.link))}' target='_blank' rel='noopener'>"
        f"{html.escape(str(r.title))}</a></td>"
        f"<td>{html.escape(str(r.company or ''))}</td>"
        f"<td>{html.escape(names[str(r.seniority)])}</td>"
        f"<td>{html.escape(str(r.location or ''))}</td>"
        f"<td>{'' if pd.isna(r.salary) else html.escape(str(r.salary))}</td>"
        "</tr>"
        for r in senior.itertuples()
    )
    table = (
        "<table><thead><tr><th>Fecha</th><th>Puesto</th><th>Empresa</th><th>Nivel</th>"
        "<th>Ubicación</th><th>Salario</th></tr></thead><tbody>" + rows + "</tbody></table>"
    )
    findings = [
        f"{summary['ads']} ofertas de datos guardadas, {summary['data_scientist']} de data "
        f"scientist; solo el {_fmt(float(str(summary['with_salary'])), 0)} % publica salario.",
        f"Descargas del {summary['first']:%d-%m-%Y} al {summary['last']:%d-%m-%Y}, con ofertas "
        f"publicadas entre el {ads['updated'].min():%d-%m-%Y} y el {ads['updated'].max():%d-%m-%Y}: "
        "todavía pocas para ver tendencias; crecerá con cada <code>invoke collect.daily</code>.",
    ]
    return [seniority, company_fig, month_fig], findings, table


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
@media (max-width: 900px) { .grid2 { grid-template-columns: 1fr; } }
"""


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


def build_jooble_dashboard(ads: pd.DataFrame, path: Path, today: date | None = None) -> Path:
    """Write the dashboard of the saved Jooble ads.

    Args:
        ads: Saved Jooble snapshots (``storage.load_snapshots``); may be empty.
        path: Destination ``.html`` file.
        today: Build date shown in the page (default: today).

    Returns:
        The path written.
    """
    today = today or date.today()
    page = _Page()
    _open_page(
        page,
        "Tus ofertas: data scientist en la Comunidad de Madrid",
        f"Generado el {today:%d-%m-%Y} con <code>invoke collect.daily</code>, con las ofertas "
        "guardadas de Jooble. El contexto del mercado está en "
        f"<a href='{HISTORY_NAME}.html'>el dashboard histórico</a>.",
        [("resumen", "Resumen"), ("ofertas", "Ofertas senior, lead y principal")],
    )
    if ads.empty:
        page.add(
            "<p class='warn'>Todavía no hay ofertas guardadas: lanza "
            "<code>invoke collect.daily</code>.</p>"
        )
        return _write(page, path)
    figs, findings, table = jooble_section(ads)
    page.add(
        "<p class='warn' id='resumen'>Datos incipientes: el histórico empieza con la primera "
        "descarga. El nivel y el rol se deducen del título; la búsqueda «data scientist» "
        "también devuelve otros puestos de datos.</p>"
    )
    page.findings(findings)
    page.charts(figs, pairs=[(0, 2)])
    page.add(
        "<h2 id='ofertas'>Ofertas senior, lead y principal de data scientist</h2>"
        f"<div class='tablewrap'>{table}</div>"
    )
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
    ads = load_snapshots(source_dir("jooble") / "ads")
    return build_jooble_dashboard(ads, folder / f"{JOOBLE_NAME}.html")


def build_all(folder: Path | None = None) -> list[Path]:
    """Build both dashboards.

    Args:
        folder: Destination folder (default: ``dashboards/``).

    Returns:
        Paths of the dashboards written.
    """
    return [build_history(folder), build_jooble(folder)]
