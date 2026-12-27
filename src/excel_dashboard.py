"""
excel_dashboard.py
==================
Module 7: A professional Excel workbook with REAL Excel charts (built with OpenPyXL).

Sheets:
  1. Dashboard            - title, India vs World key figures, key findings, 4 Excel charts
  2. Raw Data             - the original extracted observations (exactly as collected)
  3. Cleaned Data         - the validated, processed dataset
  4. Statistical Summary  - mean, median, min, max, std dev; country-wise tables; chart data
  5. Data Quality         - missing values, duplicates, validation results, cleaning actions
  6. Sources              - API, indicator codes and definitions, retrieval date, coverage, method

The charts are native Excel charts: click one in Excel and you can see the cells it
reads from. Nothing in this workbook is typed in by hand; every number comes from
the files produced by the earlier steps.

Run from the project root folder with:
    python -m src.excel_dashboard
"""

import json
import logging
import math

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.chart.marker import DataPoint
from openpyxl.chart.series import SeriesLabel
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.drawing.line import LineProperties
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

import config
from src.logging_setup import setup_logging

logger = logging.getLogger(__name__)

ANALYSIS_DIR = config.PROCESSED_DIR / "analysis"
OUTPUT_XLSX = config.EXCEL_DIR / "HealthPulse_Dashboard.xlsx"

# Styles
NAVY = "1F3864"
INDIA_BLUE = "257DE0"
WORLD_GREY = "4D4D4D"
CONTEXT_GREY = "C8C8C8"
HEADER_FILL = PatternFill("solid", fgColor=NAVY)
PASS_FILL = PatternFill("solid", fgColor="E2F0D9")
FAIL_FILL = PatternFill("solid", fgColor="F8D7DA")
HEADER_FONT = Font(bold=True, color="FFFFFF")
TITLE_FONT = Font(bold=True, size=18, color=NAVY)
SECTION_FONT = Font(bold=True, size=12, color=NAVY)
MUTED_FONT = Font(italic=True, size=9, color="666666")
THIN_BORDER = Border(bottom=Side(style="thin", color="D9D9D9"))
WRAP = Alignment(wrap_text=True, vertical="top")


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------
def cell_value(value):
    """Convert pandas/numpy values to plain Python values Excel understands."""
    if value is None:
        return None
    if hasattr(value, "item"):          # numpy number -> plain Python number
        value = value.item()
    if isinstance(value, float) and math.isnan(value):
        return None                     # missing stays an empty cell, never 0
    if value is pd.NA or value is pd.NaT:
        return None
    return value


def write_table(ws, df, start_row, start_col=1, title=None, number_format="0.00"):
    """
    Write a DataFrame as a formatted table. Returns (header_row, first_data_row, last_data_row).
    """
    row = start_row
    if title:
        ws.cell(row=row, column=start_col, value=title).font = SECTION_FONT
        row += 1
    header_row = row
    for offset, column_name in enumerate(df.columns):
        cell = ws.cell(row=row, column=start_col + offset, value=str(column_name))
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    for record in df.itertuples(index=False):
        row += 1
        for offset, value in enumerate(record):
            cell = ws.cell(row=row, column=start_col + offset, value=cell_value(value))
            cell.border = THIN_BORDER
            if isinstance(cell.value, float):
                cell.number_format = number_format
    return header_row, header_row + 1, row


def set_widths(ws, widths):
    for column_letter, width in widths.items():
        ws.column_dimensions[column_letter].width = width


def autosize(ws, max_width=45):
    """Set each column's width from its longest value (capped), for data sheets."""
    for column_cells in ws.columns:
        longest = max(len(str(c.value)) if c.value is not None else 0 for c in column_cells[:200])
        ws.column_dimensions[get_column_letter(column_cells[0].column)].width = min(max(longest + 2, 9), max_width)


def show_axes(chart):
    """Make both axes visible (newer Excel versions hide them otherwise) and gridlines light grey."""
    chart.x_axis.delete = False
    chart.y_axis.delete = False
    if chart.title is not None:
        chart.title.overlay = False        # title above the plot, not on top of it
    if chart.y_axis.majorGridlines is not None:
        chart.y_axis.majorGridlines.spPr = GraphicalProperties(ln=LineProperties(solidFill="D9D9D9"))


def readable(short_name):
    """'life_expectancy' -> 'Life expectancy at birth' (label from config.py)."""
    for info in config.INDICATORS.values():
        if info["short_name"] == short_name:
            return info["label"]
    return short_name


# ----------------------------------------------------------------------
# Load everything produced by earlier steps
# ----------------------------------------------------------------------
def load_inputs():
    needed = {
        "raw": config.RAW_DIR / "health_indicators_raw.csv",
        "clean": config.PROCESSED_DIR / "health_indicators_clean.csv",
        "summary": ANALYSIS_DIR / "summary_statistics.csv",
        "comparison": ANALYSIS_DIR / "country_comparison.csv",
        "change": ANALYSIS_DIR / "change_over_time.csv",
        "correlations": ANALYSIS_DIR / "correlations.csv",
        "india": ANALYSIS_DIR / "india_comparison.csv",
        "validation": config.PROCESSED_DIR / "validation_report.csv",
        "cleaning_log": config.PROCESSED_DIR / "cleaning_log.csv",
        "missing": config.PROCESSED_DIR / "missing_values_detail.csv",
        "outliers": config.PROCESSED_DIR / "potential_outliers.csv",
        "indicator_meta": config.EXTERNAL_DIR / "indicator_metadata.csv",
    }
    missing_files = [str(p) for p in needed.values() if not p.exists()]
    if missing_files:
        raise FileNotFoundError(f"Missing input files (run the earlier steps first): {missing_files}")
    data = {name: pd.read_csv(path) for name, path in needed.items()}
    data["manifest"] = json.loads((config.RAW_DIR / "collection_manifest.json").read_text(encoding="utf-8"))
    data["quality"] = json.loads((config.PROCESSED_DIR / "data_quality_report.json").read_text(encoding="utf-8"))
    data["findings"] = json.loads((ANALYSIS_DIR / "key_findings.json").read_text(encoding="utf-8"))
    return data


# ----------------------------------------------------------------------
# Sheet 4: Statistical Summary (built first: the Dashboard charts read from it)
# ----------------------------------------------------------------------
def build_statistical_summary(ws, data):
    ws.title = "Statistical Summary"
    ws["A1"] = "Statistical summary"
    ws["A1"].font = TITLE_FONT
    ws["A2"] = ("Observed values only (missing values excluded, never estimated). "
                "'World' is a benchmark and is excluded from country statistics and rankings.")
    ws["A2"].font = MUTED_FONT
    positions = {}

    # 1. Overall statistics
    summary = data["summary"].rename(columns={"indicator_short_name": "indicator"})
    _, _, end = write_table(ws, summary, 4, title="1. Overall statistics per indicator (13 countries, all years)")

    # 2. Latest values by country (country-wise summary)
    comparison = data["comparison"]
    wide = comparison.pivot_table(index=["country_name", "is_aggregate"], columns="indicator",
                                  values="value").reset_index()
    order = [info["short_name"] for info in config.INDICATORS.values()]
    wide = wide.sort_values(["is_aggregate", "life_expectancy"], ascending=[True, False])
    wide = wide[["country_name"] + order]
    years = comparison.groupby("indicator")["comparison_year"].first()
    wide.columns = ["country"] + [f"{s} ({int(years[s])})" for s in order]
    _, _, end = write_table(ws, wide, end + 3, title="2. Country-wise comparison: latest year with data for all countries")

    # 3. Ranked tables used by the Dashboard bar charts
    countries = comparison[~comparison["is_aggregate"]]
    start = end + 3
    ws.cell(row=start, column=1, value="3. Ranked tables (source data for Dashboard bar charts)").font = SECTION_FONT
    for col, short_name in ((1, "life_expectancy"), (4, "infant_mortality")):
        ranked = (countries[countries["indicator"] == short_name]
                  .sort_values("value", ascending=False)[["country_name", "value"]])
        ranked.columns = ["country", f"{short_name} ({int(years[short_name])})"]
        header, first, last = write_table(ws, ranked, start + 1, start_col=col, number_format="0.0")
        positions[short_name + "_ranked"] = (col, header, first, last,
                                             list(ranked["country"]))
        end = max(end, last)

    # 4. India vs World over time, used by the Dashboard line charts
    clean = data["clean"]
    series = {}
    for code, who in ((("IND", "India")), ("WLD", "World")):
        for short_name in ("life_expectancy", "infant_mortality"):
            part = clean[(clean["country_iso3"] == code) & (clean["indicator_short_name"] == short_name)]
            series[f"{who} {short_name}"] = part.set_index("year")["value"]
    trend = pd.DataFrame(series).reset_index().rename(columns={"index": "year"})
    trend = trend[["year", "India life_expectancy", "World life_expectancy",
                   "India infant_mortality", "World infant_mortality"]]
    trend.columns = ["year", "India: life expectancy (years)", "World: life expectancy (years)",
                     "India: infant mortality (per 1,000)", "World: infant mortality (per 1,000)"]
    header, first, last = write_table(ws, trend, end + 3, number_format="0.0",
                                      title="4. India and World over time (source data for Dashboard line charts)")
    positions["trend"] = (header, first, last)

    # 5. Change since 2000
    change = data["change"]
    change = change[change["indicator"].isin(["life_expectancy", "infant_mortality"])]
    change = change[["indicator", "country_name", "start_year", "start_value", "end_year",
                     "end_value", "absolute_change", "percent_change"]]
    _, _, end = write_table(ws, change, last + 3, title="5. Change from 2000 to the latest comparison year")

    # 6. Correlations
    write_table(ws, data["correlations"], end + 3, number_format="0.000",
                title="6. Correlation between indicators (countries in one year; correlation is not causation)")

    set_widths(ws, {"A": 34, "B": 24, "C": 18, "D": 26, "E": 18, "F": 18, "G": 18, "H": 16, "I": 14, "J": 14})
    ws.freeze_panes = "A4"
    return positions


# ----------------------------------------------------------------------
# Sheet 1: Dashboard
# ----------------------------------------------------------------------
def ranked_bar_chart(stats_ws, position, title):
    col, header, first, last, country_names = position
    chart = BarChart()
    chart.type = "bar"                     # horizontal bars
    chart.title = title                    # the unit is part of the title
    chart.y_axis.scaling.min = 0           # bars start at zero: no exaggeration
    chart.y_axis.number_format = "0"
    chart.x_axis.scaling.orientation = "maxMin"   # rank 1 at the top
    chart.y_axis.crosses = "max"           # keep the value axis at the bottom
    chart.legend = None
    values = Reference(stats_ws, min_col=col + 1, min_row=header, max_row=last)
    labels = Reference(stats_ws, min_col=col, min_row=first, max_row=last)
    chart.add_data(values, titles_from_data=True)
    chart.set_categories(labels)
    series = chart.series[0]
    series.graphicalProperties.solidFill = CONTEXT_GREY
    series.graphicalProperties.line.noFill = True
    if "India" in country_names:             # highlight India in blue
        point = DataPoint(idx=country_names.index("India"))
        point.graphicalProperties.solidFill = INDIA_BLUE
        point.graphicalProperties.line.noFill = True
        series.dPt.append(point)
    chart.gapWidth = 60
    chart.height, chart.width = 9, 15.5
    show_axes(chart)
    return chart


def trend_line_chart(stats_ws, trend_position, india_col, world_col, title):
    header, first, last = trend_position
    chart = LineChart()
    chart.title = title                    # the unit is part of the title
    chart.y_axis.number_format = "0"
    for col, colour, name in ((india_col, INDIA_BLUE, "India"), (world_col, WORLD_GREY, "World")):
        chart.add_data(Reference(stats_ws, min_col=col, min_row=first, max_row=last), titles_from_data=False)
        line = chart.series[-1]
        line.tx = SeriesLabel(v=name)        # short legend name
        line.graphicalProperties.line.solidFill = colour
        line.graphicalProperties.line.width = 28000  # about 2.2 pt
        line.smooth = False
    chart.set_categories(Reference(stats_ws, min_col=1, min_row=first, max_row=last))
    chart.x_axis.tickLblSkip = 4
    chart.legend.position = "b"
    chart.legend.overlay = False           # legend below the plot, not on top of it
    chart.height, chart.width = 9, 15.5
    show_axes(chart)
    return chart


def build_dashboard(ws, stats_ws, positions, data):
    ws.title = "Dashboard"
    ws.sheet_view.showGridLines = False
    manifest = data["manifest"]
    ws["A1"] = "HealthPulse: Public Health Indicators Dashboard"
    ws["A1"].font = TITLE_FONT
    ws["A2"] = (f"{len(config.COUNTRIES) - len(config.AGGREGATE_CODES)} countries + World benchmark, "
                f"{config.START_YEAR}-{config.END_YEAR}. Source: {config.SOURCE_NAME}, retrieved "
                f"{manifest['retrieved_at_utc']} (UTC) via the World Bank API.")
    ws["A2"].font = MUTED_FONT

    # Key figures: India vs World
    india = data["india"][["indicator", "unit", "comparison_year", "india_value", "world_value",
                           "india_rank_highest_first", "india_change_since_2000"]].copy()
    india["indicator"] = india["indicator"].map(readable)
    india.columns = ["Indicator", "Unit", "Year", "India", "World", "India rank (1 = highest value)",
                     "India change since 2000"]
    _, _, end = write_table(ws, india, 4, title="Key figures: India compared with the World", number_format="0.0")

    # Key findings (generated from the data by analysis.py)
    row = end + 2
    ws.cell(row=row, column=1, value="Key findings (generated automatically from the data)").font = SECTION_FONT
    for number, finding in enumerate(data["findings"]["findings"], start=1):
        row += 1
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=10)
        cell = ws.cell(row=row, column=1, value=f"{number}. {finding}")
        cell.alignment = WRAP
        ws.row_dimensions[row].height = 15 * math.ceil(len(cell.value) / 130) + 4

    # Four native Excel charts
    chart_row = row + 2
    ws.cell(row=chart_row, column=1, value="Charts (native Excel charts; data in 'Statistical Summary')").font = SECTION_FONT
    le_year = int(data["findings"]["comparison_years"]["life_expectancy"])
    imr_year = int(data["findings"]["comparison_years"]["infant_mortality"])
    ws.add_chart(ranked_bar_chart(stats_ws, positions["life_expectancy_ranked"],
                                  f"Life expectancy at birth (years), {le_year}"), f"A{chart_row + 1}")
    ws.add_chart(ranked_bar_chart(stats_ws, positions["infant_mortality_ranked"],
                                  f"Infant mortality (deaths per 1,000 live births), {imr_year}"),
                 f"F{chart_row + 1}")
    ws.add_chart(trend_line_chart(stats_ws, positions["trend"], 2, 3,
                                  "Life expectancy at birth (years): India vs World"), f"A{chart_row + 20}")
    ws.add_chart(trend_line_chart(stats_ws, positions["trend"], 4, 5,
                                  "Infant mortality (deaths per 1,000 live births): India vs World"),
                 f"F{chart_row + 20}")
    ws.cell(row=chart_row + 39, column=1, value=config.SOURCE_ATTRIBUTION).font = MUTED_FONT

    set_widths(ws, {"A": 40, "B": 30, "C": 8, "D": 10, "E": 10, "F": 16, "G": 14, "H": 12, "I": 12, "J": 12})


# ----------------------------------------------------------------------
# Sheets 2 and 3: data tables
# ----------------------------------------------------------------------
def build_data_sheet(ws, df, title, note):
    ws.title = title
    ws["A1"] = title
    ws["A1"].font = TITLE_FONT
    ws["A2"] = note
    ws["A2"].font = MUTED_FONT
    header, _, last = write_table(ws, df, 4, number_format="0.000")
    ws.auto_filter.ref = f"A{header}:{get_column_letter(len(df.columns))}{last}"
    ws.freeze_panes = f"A{header + 1}"
    autosize(ws)


# ----------------------------------------------------------------------
# Sheet 5: Data Quality
# ----------------------------------------------------------------------
def build_data_quality(ws, data):
    ws.title = "Data Quality"
    ws["A1"] = "Data quality"
    ws["A1"].font = TITLE_FONT
    quality = data["quality"]
    overall = "PASS" if (data["validation"]["status"] == "PASS").all() else "FAIL"
    ws["A2"] = f"Overall validation result: {overall}"
    ws["A2"].font = Font(bold=True, size=13, color="2E7D32" if overall == "PASS" else "C62828")

    summary = pd.DataFrame([
        ("Raw rows collected", quality["raw_rows"]),
        ("Rows after cleaning", quality["clean_rows"]),
        ("Observed values", quality["observed_values"]),
        ("Missing values (kept as missing, not estimated)", quality["missing_values"]),
        ("Missing values (%)", quality["missing_percent"]),
        ("Impossible values (outside logical limits)", quality["out_of_range_values"]),
        ("Potential outliers flagged for review (kept)", quality["potential_outliers_flagged"]),
        ("Duplicate rows removed", int(data["cleaning_log"].loc[
            data["cleaning_log"]["check"] == "Exact duplicate rows", "rows_affected"].sum())),
    ], columns=["Measure", "Value"], dtype=object)  # object keeps whole numbers whole
    _, _, end = write_table(ws, summary, 4, title="1. Summary")

    missing_by_indicator = pd.DataFrame(list(quality["missing_by_indicator"].items()),
                                        columns=["indicator_code", "missing_values"])
    _, _, end = write_table(ws, missing_by_indicator, end + 3, title="2. Missing values by indicator")

    header, first, last = write_table(ws, data["validation"], end + 3, title="3. Validation results (validation.py)")
    for r in range(first, last + 1):
        status_cell = ws.cell(row=r, column=2)
        status_cell.fill = PASS_FILL if status_cell.value == "PASS" else FAIL_FILL
        status_cell.font = Font(bold=True)

    _, _, end = write_table(ws, data["cleaning_log"], last + 3, title="4. Cleaning actions (data_cleaning.py)")
    for r in range(4, end + 1):
        for c in range(1, 6):
            ws.cell(row=r, column=c).alignment = WRAP
    _, _, end = write_table(ws, data["missing"], end + 3, title="5. Every missing value (country, indicator, year)")
    write_table(ws, data["outliers"], end + 3, number_format="0.000",
                title="6. Potential outliers: unusual year-to-year changes, kept and flagged for human review")
    set_widths(ws, {"A": 46, "B": 26, "C": 48, "D": 26, "E": 60, "F": 22})


# ----------------------------------------------------------------------
# Sheet 6: Sources
# ----------------------------------------------------------------------
def build_sources(ws, data):
    ws.title = "Sources"
    ws["A1"] = "Sources and methodology"
    ws["A1"].font = TITLE_FONT
    manifest = data["manifest"]
    years = data["findings"]["comparison_years"]
    facts = pd.DataFrame([
        ("Data source", config.SOURCE_NAME),
        ("API base URL", config.API_BASE_URL),
        ("API documentation", config.API_DOCUMENTATION_URL),
        ("Data licence", config.DATA_LICENSE),
        ("Retrieval date and time (UTC)", manifest["retrieved_at_utc"]),
        ("Collection run ID", manifest["run_id"]),
        ("Original JSON responses", manifest["original_json_folder"]),
        ("Countries requested", ", ".join(f"{k} ({v})" for k, v in config.COUNTRIES.items())),
        ("Years requested", manifest["years_requested"]),
        ("Records received", manifest["total_records"]),
        ("Records with a value", manifest["total_records_with_value"]),
        ("Latest comparison year per indicator", ", ".join(f"{k}: {v}" for k, v in years.items())),
    ], columns=["Item", "Detail"])
    _, _, end = write_table(ws, facts, 3, title="1. Data source and coverage")

    meta = data["indicator_meta"][["indicator_code", "indicator_name", "unit_used_in_project",
                                   "definition", "source_organization"]]
    header, first, end = write_table(ws, meta, end + 3, title="2. Indicator codes and official definitions")
    for r in range(first, end + 1):
        for c in range(1, 6):
            ws.cell(row=r, column=c).alignment = WRAP
        ws.row_dimensions[r].height = 165

    method = [
        "1. Collection: Python 'requests' sends HTTP GET requests to the World Bank API (JSON format), "
        "page by page (100 records per page), with timeouts, retries and status-code checks. Every response "
        "is saved unchanged in data/raw/api_responses/.",
        "2. Extraction: nested JSON records are flattened into a raw CSV table without changing any value.",
        "3. Cleaning: text trimmed, types converted, duplicates checked, units added, missing values kept as "
        "missing (no imputation), impossible values and unusual year-to-year jumps flagged (not deleted).",
        "4. Validation: 10 automated PASS/FAIL rules (columns, identifiers, years, types, duplicates, logical "
        "limits, completeness), plus 13 automated tests of the validation code (pytest).",
        "5. Analysis: Pandas/NumPy summary statistics, rankings, change since 2000 and Pearson/Spearman "
        "correlations. Countries are compared in the latest year in which all of them have data.",
        "6. Limitations: 13 selected countries (not a random sample); World Bank values for recent years are "
        "often modelled estimates and may be revised; correlations describe association, not causation.",
    ]
    row = end + 3
    ws.cell(row=row, column=1, value="3. Methodology notes").font = SECTION_FONT
    for line in method:
        row += 1
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=5)
        cell = ws.cell(row=row, column=1, value=line)
        cell.alignment = WRAP
        ws.row_dimensions[row].height = 30
    set_widths(ws, {"A": 34, "B": 42, "C": 26, "D": 70, "E": 55})


def run_excel_dashboard():
    config.EXCEL_DIR.mkdir(parents=True, exist_ok=True)
    data = load_inputs()

    workbook = Workbook()
    dashboard_ws = workbook.active
    raw_ws = workbook.create_sheet()
    clean_ws = workbook.create_sheet()
    stats_ws = workbook.create_sheet()
    quality_ws = workbook.create_sheet()
    sources_ws = workbook.create_sheet()

    positions = build_statistical_summary(stats_ws, data)
    build_dashboard(dashboard_ws, stats_ws, positions, data)
    build_data_sheet(raw_ws, data["raw"], "Raw Data",
                     "Original observations exactly as extracted from the World Bank API (empty cell = missing).")
    build_data_sheet(clean_ws, data["clean"], "Cleaned Data",
                     "Validated dataset after cleaning. value_status shows observed/missing; flags mark values for review.")
    build_data_quality(quality_ws, data)
    build_sources(sources_ws, data)

    workbook.save(OUTPUT_XLSX)
    charts = len(dashboard_ws._charts)
    logger.info("Saved Excel workbook: %s", OUTPUT_XLSX)

    print()
    print("EXCEL DASHBOARD CREATED")
    print("=" * 60)
    print(f"File   : {OUTPUT_XLSX.relative_to(config.PROJECT_ROOT)}")
    print(f"Sheets : {', '.join(workbook.sheetnames)}")
    print(f"Charts : {charts} native Excel charts on the Dashboard")
    print(f"Rows   : Raw Data = {len(data['raw'])}, Cleaned Data = {len(data['clean'])}")
    print("=" * 60)
    print("Excel dashboard finished successfully.")


if __name__ == "__main__":
    setup_logging()
    run_excel_dashboard()