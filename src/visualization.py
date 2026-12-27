"""
visualization.py
================
Module 6: Professional graphs (PNG, high resolution) with Matplotlib and Seaborn.

Input : data/processed/health_indicators_clean.csv
        data/processed/analysis/country_comparison.csv
        data/processed/analysis/correlations.csv
        data/processed/analysis/key_findings.json
Output: outputs/graphs/01_...png to 07_...png

Design rules used for every graph:
  * Title, axis labels with units, readable fonts, source line at the bottom.
  * Bar charts always start at zero (a cut-off axis exaggerates differences).
  * Emphasis instead of rainbow: India in blue, World benchmark in dark grey,
    other countries in light grey. Colour never carries meaning on its own:
    every highlighted line or bar is also labelled with text.
  * Missing values are not drawn and not filled in; lines simply stop where
    the World Bank has no data, and the comparison year is stated on the chart.

Run from the project root folder with:
    python -m src.visualization
"""

import logging

import matplotlib

matplotlib.use("Agg")  # draw straight to files; no pop-up windows needed

import matplotlib.pyplot as plt  # noqa: E402  (must come after matplotlib.use)
import pandas as pd  # noqa: E402
import seaborn as sns  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

import config  # noqa: E402
from src.logging_setup import setup_logging  # noqa: E402

logger = logging.getLogger(__name__)

CLEAN_CSV = config.PROCESSED_DIR / "health_indicators_clean.csv"
ANALYSIS_DIR = config.PROCESSED_DIR / "analysis"

# ----------------------------------------------------------------------
# Colours (checked for colour-blind safety: blue vs greys differ in lightness)
# ----------------------------------------------------------------------
INDIA_BLUE = "#257de0"
WORLD_GREY = "#4d4d4d"
CONTEXT_GREY = "#c8c8c8"
TEXT_DARK = "#191919"
TEXT_MUTED = "#666666"
GRID_GREY = "#e6e6e6"
BLUE_RAMP = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]

FOCUS = "IND"
WORLD = "WLD"
SOUTH_ASIA = ["IND", "BGD", "PAK", "LKA", "NPL"]
DPI = 200


def apply_style():
    """One consistent, clean look for every graph."""
    plt.rcParams.update({
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "axes.edgecolor": GRID_GREY,
        "axes.labelcolor": TEXT_DARK,
        "axes.titlesize": 14,
        "axes.titleweight": "bold",
        "axes.labelsize": 11,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.color": GRID_GREY,
        "grid.linewidth": 0.8,
        "xtick.color": TEXT_MUTED,
        "ytick.color": TEXT_MUTED,
        "xtick.labelsize": 10,
        "ytick.labelsize": 10,
        "font.size": 10,
        "legend.frameon": False,
    })


def finish(fig, file_name, title, subtitle, note=None):
    """Add title, subtitle and source line, then save as a high-resolution PNG."""
    fig.suptitle(title, x=0.02, y=0.985, ha="left", fontsize=14, fontweight="bold", color=TEXT_DARK)
    fig.text(0.02, 0.935, subtitle, ha="left", fontsize=10.5, color=TEXT_MUTED)
    source = config.SOURCE_ATTRIBUTION
    if note:
        source = f"{note}\n{source}"
    fig.text(0.02, 0.015, source, ha="left", va="bottom", fontsize=8.5, color=TEXT_MUTED)
    path = config.GRAPHS_DIR / file_name
    fig.savefig(path, dpi=DPI)
    plt.close(fig)
    logger.info("Saved graph: %s", path.name)
    return path


def unit_of(short_name):
    code = next(c for c, i in config.INDICATORS.items() if i["short_name"] == short_name)
    return config.INDICATORS[code]["unit"]


# ----------------------------------------------------------------------
# Line charts: trends over time (graphs 1 and 4)
# ----------------------------------------------------------------------
def trend_chart(observed, short_name, title, y_label, file_name, label_extremes=True):
    data = observed[observed["indicator_short_name"] == short_name]
    fig, ax = plt.subplots(figsize=(10, 6.2))
    fig.subplots_adjust(left=0.08, right=0.84, top=0.86, bottom=0.14)

    # Context: every other country as a thin light-grey line
    for code, series in data.groupby("country_iso3"):
        if code in (FOCUS, WORLD):
            continue
        ax.plot(series["year"], series["value"], color=CONTEXT_GREY, linewidth=1.2, zorder=1)

    # Emphasis: World and India
    world = data[data["country_iso3"] == WORLD]
    india = data[data["country_iso3"] == FOCUS]
    ax.plot(world["year"], world["value"], color=WORLD_GREY, linewidth=2, zorder=2)
    ax.plot(india["year"], india["value"], color=INDIA_BLUE, linewidth=2.5, zorder=3)

    # Direct labels at the right-hand end (instead of a legend)
    last_year = data["year"].max()
    labels = [(india, "India", INDIA_BLUE, "bold"), (world, "World", WORLD_GREY, "bold")]
    if label_extremes:
        latest = data[(data["year"] == last_year) & ~data["country_iso3"].isin([FOCUS, WORLD])]
        for row in (latest.loc[latest["value"].idxmax()], latest.loc[latest["value"].idxmin()]):
            series = data[data["country_iso3"] == row["country_iso3"]]
            labels.append((series, row["country_name"], TEXT_MUTED, "normal"))
    placed = []
    span = data["value"].max() - data["value"].min()
    for series, text, colour, weight in sorted(labels, key=lambda item: item[0]["value"].iloc[-1]):
        x, y = series["year"].iloc[-1], series["value"].iloc[-1]
        # nudge labels apart so they never overlap
        while any(abs(y - p) < span * 0.045 for p in placed):
            y += span * 0.045
        placed.append(y)
        ax.annotate(f"{text} ({series['value'].iloc[-1]:.1f})", xy=(x, series["value"].iloc[-1]),
                    xytext=(last_year + 0.6, y), textcoords="data", color=colour if weight == "bold" else TEXT_MUTED,
                    fontsize=10, fontweight=weight, va="center", annotation_clip=False)

    ax.set_xlim(config.START_YEAR, last_year)
    ax.set_xlabel("Year")
    ax.set_ylabel(y_label)
    ax.set_xticks(range(config.START_YEAR, last_year + 1, 4))
    n_countries = data.loc[data["country_iso3"] != WORLD, "country_iso3"].nunique()
    return finish(fig, file_name, title,
                  f"India (blue) and World average (dark grey); grey lines = the other "
                  f"{n_countries - 1} selected countries, {config.START_YEAR}-{last_year}")


# ----------------------------------------------------------------------
# Bar charts: country comparison in one year (graphs 2 and 3)
# ----------------------------------------------------------------------
def ranked_bar_chart(comparison, short_name, title, x_label, file_name, higher_is_better):
    data = comparison[comparison["indicator"] == short_name]
    countries = data[~data["is_aggregate"]].sort_values("value")
    world_value = data.loc[data["is_aggregate"], "value"]
    year = int(data["comparison_year"].iloc[0])

    fig, ax = plt.subplots(figsize=(10, 6.4))
    fig.subplots_adjust(left=0.17, right=0.95, top=0.86, bottom=0.14)
    colours = [INDIA_BLUE if c == FOCUS else CONTEXT_GREY for c in countries["country_iso3"]]
    bars = ax.barh(countries["country_name"], countries["value"], color=colours, height=0.68, zorder=2)

    # Value at the end of each bar (13 bars: readable, and replaces a table)
    for bar, value, code in zip(bars, countries["value"], countries["country_iso3"]):
        ax.text(bar.get_width() + countries["value"].max() * 0.01, bar.get_y() + bar.get_height() / 2,
                f"{value:.1f}", va="center", fontsize=9, zorder=4,
                color=TEXT_DARK if code == FOCUS else TEXT_MUTED,
                fontweight="bold" if code == FOCUS else "normal",
                bbox={"boxstyle": "square,pad=0.15", "facecolor": "white", "edgecolor": "none"})

    if not world_value.empty:
        w = float(world_value.iloc[0])
        ax.axvline(w, color=WORLD_GREY, linewidth=1.5, zorder=3)
        ax.text(w, len(countries) - 0.35, f" World: {w:.1f}", color=WORLD_GREY, fontsize=9.5,
                fontweight="bold", va="bottom")

    ax.set_xlim(0, countries["value"].max() * 1.12)  # bars start at zero
    ax.set_xlabel(x_label)
    ax.grid(axis="y", visible=False)
    for label in ax.get_yticklabels():
        if label.get_text() == config.COUNTRIES[FOCUS]:
            label.set_color(INDIA_BLUE)
            label.set_fontweight("bold")
    direction = "higher is better" if higher_is_better else "lower is better"
    return finish(fig, file_name, title,
                  f"Selected countries in {year} (latest year with data for all of them); {direction}")


# ----------------------------------------------------------------------
# Graph 5: scatter plot of two indicators
# ----------------------------------------------------------------------
def scatter_chart(comparison, correlations, file_name):
    le = comparison[(comparison["indicator"] == "life_expectancy") & ~comparison["is_aggregate"]]
    imr = comparison[(comparison["indicator"] == "infant_mortality") & ~comparison["is_aggregate"]]
    data = le.merge(imr, on=["country_iso3", "country_name"], suffixes=("_le", "_imr"))
    year = int(data["comparison_year_le"].iloc[0])
    pair = correlations[(correlations["indicator_1"] == "life_expectancy") &
                        (correlations["indicator_2"] == "infant_mortality")].iloc[0]

    fig, ax = plt.subplots(figsize=(10, 6.6))
    fig.subplots_adjust(left=0.09, right=0.96, top=0.86, bottom=0.16)
    is_india = data["country_iso3"] == FOCUS
    ax.scatter(data.loc[~is_india, "value_imr"], data.loc[~is_india, "value_le"], s=70,
               color=CONTEXT_GREY, edgecolor="white", linewidth=2, zorder=2)
    ax.scatter(data.loc[is_india, "value_imr"], data.loc[is_india, "value_le"], s=110,
               color=INDIA_BLUE, edgecolor="white", linewidth=2, zorder=3)

    # Label every country (13 points: identity matters here). Offsets avoid overlaps.
    offsets = {"JPN": (8, 4), "GBR": (8, -10), "USA": (8, 4), "CHN": (-8, -2), "LKA": (8, -8),
               "BRA": (8, -8), "BGD": (8, 4), "IDN": (8, -10), "IND": (9, 6), "NPL": (8, -10),
               "ZAF": (8, 2), "PAK": (-8, 8), "NGA": (-8, 8)}
    for _, row in data.iterrows():
        dx, dy = offsets.get(row["country_iso3"], (8, 0))
        ax.annotate(row["country_name"], (row["value_imr"], row["value_le"]), xytext=(dx, dy),
                    textcoords="offset points", fontsize=9.5, ha="left" if dx > 0 else "right",
                    color=INDIA_BLUE if row["country_iso3"] == FOCUS else TEXT_MUTED,
                    fontweight="bold" if row["country_iso3"] == FOCUS else "normal")

    ax.set_xlabel(f"Infant mortality rate ({unit_of('infant_mortality')})")
    ax.set_ylabel(f"Life expectancy at birth ({unit_of('life_expectancy')})")
    ax.set_xlim(0, data["value_imr"].max() * 1.1)
    ax.text(0.98, 0.95, f"Pearson r = {pair['pearson_r']:.2f}\nSpearman \u03c1 = {pair['spearman_rho']:.2f}\n"
            f"n = {int(pair['countries_used'])} countries",
            transform=ax.transAxes, ha="right", va="top", fontsize=10, color=TEXT_DARK,
            bbox={"boxstyle": "round,pad=0.5", "facecolor": "white", "edgecolor": GRID_GREY})
    return finish(fig, file_name,
                  "Countries with lower infant mortality tend to have higher life expectancy",
                  f"Each dot is one country in {year}; India highlighted in blue",
                  note="Correlation shows that the two indicators move together; it does not show that one causes the other.")


# ----------------------------------------------------------------------
# Graph 6: heatmap of all indicators across countries
# ----------------------------------------------------------------------
def heatmap_chart(comparison, file_name):
    order = [info["short_name"] for info in config.INDICATORS.values()]
    years = comparison.groupby("indicator")["comparison_year"].first()
    table = comparison.pivot_table(index="country_name", columns="indicator", values="value")[order]
    countries_first = table.drop(index=config.COUNTRIES[WORLD]).sort_values("life_expectancy", ascending=False)
    table = pd.concat([countries_first, table.loc[[config.COUNTRIES[WORLD]]]])

    # Colour = position within each column (0 = lowest country, 1 = highest),
    # because the indicators have different units and scales. The numbers shown are real values.
    scaled = (table - table.min()) / (table.max() - table.min())
    column_labels = [f"{config.INDICATORS[next(c for c, i in config.INDICATORS.items() if i['short_name'] == s)]['label']}"
                     f"\n{unit_of(s)}\n({int(years[s])})" for s in order]
    column_labels = [lbl.replace(" (modeled estimate)", "").replace("Current health", "Health").replace("deaths per ", "per ")
                     .replace("% of children ages 12-23 months", "% of children 12-23 m") for lbl in column_labels]

    fig, ax = plt.subplots(figsize=(12, 8))
    fig.subplots_adjust(left=0.15, right=0.98, top=0.88, bottom=0.17)
    cmap = LinearSegmentedColormap.from_list("blue_ramp", BLUE_RAMP)
    sns.heatmap(scaled, ax=ax, cmap=cmap, cbar=False, linewidths=2, linecolor="white",
                annot=table.round(1).values, fmt="", annot_kws={"fontsize": 9.5})
    # Readable text: white on dark cells, dark on light cells
    for text, value in zip(ax.texts, scaled.values.flatten()):
        text.set_color("white" if value > 0.55 else TEXT_DARK)
    ax.set_xticklabels(column_labels, rotation=0, fontsize=8.5)
    ax.grid(False)  # no gridlines on top of the coloured cells
    ax.set_xlabel("")
    ax.set_ylabel("")
    ax.tick_params(axis="both", length=0)
    for label in ax.get_yticklabels():
        if label.get_text() == config.COUNTRIES[FOCUS]:
            label.set_color(INDIA_BLUE)
            label.set_fontweight("bold")
    ax.axhline(len(table) - 1, color=TEXT_DARK, linewidth=1)  # separate World from countries
    return finish(fig, file_name, "Six health indicators across the selected countries",
                  "Darker cell = higher value within that column (not 'better'); numbers are the actual values",
                  note="Countries sorted by life expectancy. Maternal mortality and health expenditure use 2023, "
                       "the latest year with data for all countries.")


# ----------------------------------------------------------------------
# Graph 7: country comparison, India vs South Asian neighbours (small multiples)
# ----------------------------------------------------------------------
def south_asia_comparison(comparison, file_name):
    order = [info["short_name"] for info in config.INDICATORS.values()]
    fig, axes = plt.subplots(2, 3, figsize=(13, 7.6))
    fig.subplots_adjust(left=0.08, right=0.98, top=0.85, bottom=0.12, hspace=0.55, wspace=0.55)
    codes = SOUTH_ASIA + [WORLD]
    for ax, short_name in zip(axes.flatten(), order):
        data = comparison[(comparison["indicator"] == short_name) & comparison["country_iso3"].isin(codes)]
        data = data.set_index("country_iso3").loc[codes[::-1]]
        colours = [INDIA_BLUE if c == FOCUS else WORLD_GREY if c == WORLD else CONTEXT_GREY for c in data.index]
        bars = ax.barh(data["country_name"], data["value"], color=colours, height=0.65, zorder=2)
        for bar, value in zip(bars, data["value"]):
            ax.text(bar.get_width() + data["value"].max() * 0.02, bar.get_y() + bar.get_height() / 2,
                    f"{value:.1f}", va="center", fontsize=8.5, color=TEXT_MUTED)
        info = config.INDICATORS[next(c for c, i in config.INDICATORS.items() if i["short_name"] == short_name)]
        year = int(data["comparison_year"].iloc[0])
        ax.set_title(f"{info['label'].replace(' (modeled estimate)', '')} ({year})", fontsize=10.5,
                     loc="left", fontweight="bold")
        ax.set_xlabel(info["unit"], fontsize=9)
        ax.set_xlim(0, data["value"].max() * 1.25)  # every panel starts at zero
        ax.grid(axis="y", visible=False)
        ax.tick_params(axis="y", labelsize=9)
        for label in ax.get_yticklabels():
            if label.get_text() == config.COUNTRIES[FOCUS]:
                label.set_color(INDIA_BLUE)
                label.set_fontweight("bold")
    return finish(fig, file_name, "India compared with its South Asian neighbours and the World",
                  "Latest year with data for all countries; each panel has its own scale and unit",
                  note="Mortality panels: lower is better. Life expectancy and immunization: higher is better. "
                       "Health expenditure: share of GDP spent on health.")


def run_visualization():
    config.GRAPHS_DIR.mkdir(parents=True, exist_ok=True)
    for path in (CLEAN_CSV, ANALYSIS_DIR / "country_comparison.csv", ANALYSIS_DIR / "correlations.csv"):
        if not path.exists():
            raise FileNotFoundError(f"{path} not found. Run data_cleaning and analysis first.")
    clean = pd.read_csv(CLEAN_CSV)
    observed = clean[clean["value"].notna()]
    comparison = pd.read_csv(ANALYSIS_DIR / "country_comparison.csv")
    correlations = pd.read_csv(ANALYSIS_DIR / "correlations.csv")

    apply_style()
    saved = [
        trend_chart(observed, "life_expectancy", "Life expectancy was higher in 2024 than in 2000 in every selected country",
                    "Life expectancy at birth (years)", "01_life_expectancy_trends.png"),
        ranked_bar_chart(comparison, "life_expectancy", "Life expectancy at birth by country",
                         "Life expectancy at birth (years)", "02_life_expectancy_by_country.png",
                         higher_is_better=True),
        ranked_bar_chart(comparison, "infant_mortality", "Infant mortality rate by country",
                         "Infant deaths per 1,000 live births", "03_infant_mortality_by_country.png",
                         higher_is_better=False),
        trend_chart(observed, "infant_mortality", "Infant mortality was lower in 2024 than in 2000 in every selected country",
                    "Infant deaths per 1,000 live births", "04_infant_mortality_trends.png"),
        scatter_chart(comparison, correlations, "05_life_expectancy_vs_infant_mortality.png"),
        heatmap_chart(comparison, "06_indicator_heatmap.png"),
        south_asia_comparison(comparison, "07_south_asia_comparison.png"),
    ]
    print()
    print("GRAPHS CREATED")
    print("=" * 60)
    for path in saved:
        print(f"    {path.relative_to(config.PROJECT_ROOT)}")
    print("=" * 60)
    print(f"{len(saved)} graphs saved at {DPI} dpi.")
    print("Visualization finished successfully.")


if __name__ == "__main__":
    setup_logging()
    run_visualization()