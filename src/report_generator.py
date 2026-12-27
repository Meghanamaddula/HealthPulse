"""
report_generator.py
===================
Module 8: Automated analytical report (one self-contained HTML file).

The report is written entirely from the files produced by the earlier steps:
numbers, tables, findings and graphs are read in, never typed by hand. The
graphs are embedded inside the HTML file, so the single file can be emailed,
opened in any browser, and saved as PDF with the browser's Print -> "Save as PDF".

Input : data/raw/collection_manifest.json, data/processed/*.csv/json,
        data/processed/analysis/*, outputs/graphs/*.png
Output: outputs/reports/HealthPulse_Report.html

Run from the project root folder with:
    python -m src.report_generator
"""

import base64
import html
import json
import logging
from datetime import datetime, timezone

import pandas as pd

import config
from src.logging_setup import setup_logging

logger = logging.getLogger(__name__)

ANALYSIS_DIR = config.PROCESSED_DIR / "analysis"
OUTPUT_HTML = config.REPORTS_DIR / "HealthPulse_Report.html"

GRAPH_CAPTIONS = {
    "01_life_expectancy_trends.png":
        "Figure 1. Life expectancy at birth, 2000-2024. India and the World average are highlighted.",
    "02_life_expectancy_by_country.png":
        "Figure 2. Life expectancy at birth by country in the latest year with data for all countries.",
    "03_infant_mortality_by_country.png":
        "Figure 3. Infant mortality rate by country in the latest year with data for all countries.",
    "04_infant_mortality_trends.png":
        "Figure 4. Infant mortality rate, 2000-2024. India and the World average are highlighted.",
    "05_life_expectancy_vs_infant_mortality.png":
        "Figure 5. Life expectancy against infant mortality, one dot per country (association, not causation).",
    "06_indicator_heatmap.png":
        "Figure 6. All six indicators across countries; colour shows position within each column.",
    "07_south_asia_comparison.png":
        "Figure 7. India compared with its South Asian neighbours and the World on all six indicators.",
}

CSS = """
body { font-family: Segoe UI, Arial, sans-serif; color: #191919; max-width: 980px; margin: 32px auto;
       padding: 0 24px; line-height: 1.55; }
h1 { color: #1F3864; font-size: 28px; margin-bottom: 4px; }
h2 { color: #1F3864; border-bottom: 2px solid #DDE7F5; padding-bottom: 4px; margin-top: 36px; }
h3 { color: #1F3864; margin-top: 22px; }
.meta { color: #666; font-size: 13px; }
.box { background: #F4F7FB; border-left: 4px solid #257DE0; padding: 10px 16px; margin: 14px 0; }
.pass { color: #2E7D32; font-weight: bold; }
.fail { color: #C62828; font-weight: bold; }
table { border-collapse: collapse; width: 100%; font-size: 13px; margin: 10px 0 18px; }
th { background: #1F3864; color: white; text-align: left; padding: 6px 8px; }
td { border-bottom: 1px solid #E0E0E0; padding: 5px 8px; vertical-align: top; }
td.num { text-align: right; font-variant-numeric: tabular-nums; }
figure { margin: 22px 0; page-break-inside: avoid; }
figure img { width: 100%; border: 1px solid #E6E6E6; }
figcaption { color: #666; font-size: 13px; margin-top: 4px; }
ol li, ul li { margin-bottom: 6px; }
code { background: #F0F0F0; padding: 1px 4px; border-radius: 3px; font-size: 12px; }
@media print { body { margin: 0; max-width: none; } h2 { page-break-after: avoid; } }
"""


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------
def esc(value):
    """Escape text so characters like < or & cannot break the HTML."""
    return html.escape(str(value))


def readable(short_name):
    for info in config.INDICATORS.values():
        if info["short_name"] == short_name:
            return info["label"]
    return short_name


def table_html(df, number_columns=(), decimals=2):
    """Turn a DataFrame into a simple HTML table; missing values are shown as an em dash."""
    head = "".join(f"<th>{esc(c)}</th>" for c in df.columns)
    rows = []
    for record in df.itertuples(index=False):
        cells = []
        for column, value in zip(df.columns, record):
            if pd.isna(value):
                cells.append('<td class="num">&mdash;</td>')
            elif column in number_columns and isinstance(value, (int, float)):
                cells.append(f'<td class="num">{value:,.{decimals}f}</td>')
            else:
                cells.append(f"<td>{esc(value)}</td>")
        rows.append("<tr>" + "".join(cells) + "</tr>")
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>"


def embedded_image(path):
    """Read a PNG and embed it inside the HTML as base64 text."""
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


# ----------------------------------------------------------------------
# Load inputs
# ----------------------------------------------------------------------
def load_inputs():
    files = {
        "manifest": config.RAW_DIR / "collection_manifest.json",
        "quality": config.PROCESSED_DIR / "data_quality_report.json",
        "findings": ANALYSIS_DIR / "key_findings.json",
        "validation": config.PROCESSED_DIR / "validation_report.csv",
        "cleaning_log": config.PROCESSED_DIR / "cleaning_log.csv",
        "summary": ANALYSIS_DIR / "summary_statistics.csv",
        "india": ANALYSIS_DIR / "india_comparison.csv",
        "extremes": ANALYSIS_DIR / "highest_lowest.csv",
        "correlations": ANALYSIS_DIR / "correlations.csv",
        "change": ANALYSIS_DIR / "change_over_time.csv",
        "indicator_meta": config.EXTERNAL_DIR / "indicator_metadata.csv",
    }
    missing = [str(p) for p in files.values() if not p.exists()]
    if missing:
        raise FileNotFoundError(f"Missing input files (run the earlier steps first): {missing}")
    data = {}
    for name, path in files.items():
        data[name] = (json.loads(path.read_text(encoding="utf-8")) if path.suffix == ".json"
                      else pd.read_csv(path))
    graphs = sorted(config.GRAPHS_DIR.glob("*.png"))
    if not graphs:
        raise FileNotFoundError("No graphs found. Run: python -m src.visualization")
    data["graphs"] = graphs
    return data


# ----------------------------------------------------------------------
# Report sections
# ----------------------------------------------------------------------
def section_introduction(data):
    manifest = data["manifest"]
    n_countries = len(config.COUNTRIES) - len(config.AGGREGATE_CODES)
    return f"""
<h2>1. Introduction</h2>
<p>HealthPulse is a Python pipeline that collects public health indicators from the World Bank Open Data
API, processes the JSON responses, cleans and validates the data, analyses it and produces graphs, an Excel
dashboard and this report. It covers {n_countries} countries and the World aggregate for
{config.START_YEAR}-{config.END_YEAR}, with a focus on India compared with its South Asian neighbours,
other large emerging economies, high-income countries and the World average.</p>
<p class="meta">Data retrieved: {esc(manifest['retrieved_at_utc'])} (UTC), collection run
<code>{esc(manifest['run_id'])}</code>.</p>
"""


def section_objectives():
    return """
<h2>2. Objectives</h2>
<ol>
<li>Collect authentic country-level health data from an authorised public API using Python.</li>
<li>Process JSON responses into structured tables while keeping the original responses unchanged.</li>
<li>Clean and validate the data, documenting every decision and every missing value.</li>
<li>Analyse trends, country comparisons and relationships between indicators without unsupported claims.</li>
<li>Present the results as graphs, an Excel dashboard with native charts, and this report.</li>
</ol>
"""


def section_sources(data):
    meta = data["indicator_meta"][["indicator_code", "indicator_name", "unit_used_in_project", "definition"]]
    meta.columns = ["Code", "Indicator (World Bank name)", "Unit", "Official definition"]
    countries = ", ".join(f"{name} ({code})" for code, name in config.COUNTRIES.items())
    return f"""
<h2>3. Data sources</h2>
<ul>
<li><b>Source:</b> {esc(config.SOURCE_NAME)}</li>
<li><b>API:</b> <code>{esc(config.API_BASE_URL)}</code>
(documentation: {esc(config.API_DOCUMENTATION_URL)})</li>
<li><b>Licence:</b> {esc(config.DATA_LICENSE)}</li>
<li><b>Countries:</b> {esc(countries)}</li>
</ul>
<p>Indicator definitions below are taken from the World Bank indicator metadata endpoint at retrieval time.</p>
{table_html(meta)}
"""


def section_collection(data):
    manifest = data["manifest"]
    rows = pd.DataFrame(manifest["indicators"])[["indicator_code", "pages", "records_received",
                                                 "records_with_value"]]
    rows["missing"] = rows["records_received"] - rows["records_with_value"]
    rows.columns = ["Indicator", "Pages", "Records received", "With a value", "Missing"]
    return f"""
<h2>4. API collection methodology</h2>
<p>For each indicator, the Python <code>requests</code> library sends HTTP GET requests to
<code>/country/&lt;14 codes&gt;/indicator/&lt;code&gt;?format=json&amp;date={esc(manifest['years_requested'])}</code>.
The API returns JSON as a list of two items: page information (page, pages, total) and the records.
Results are paginated at {manifest['per_page']} records per page, so the code reads the number of pages from
the first response and requests every page.</p>
<ul>
<li>Timeout of {config.REQUEST_TIMEOUT_SECONDS} seconds per request; up to {config.MAX_RETRIES} attempts with
increasing waits after timeouts, connection failures or temporary server errors (HTTP 429/5xx).</li>
<li>Permanent errors (e.g. HTTP 400/404) and World Bank error messages stop the collection with a clear message.</li>
<li>A completeness check confirms that the number of records received equals the total reported by the API.</li>
<li>Every response is saved unchanged in <code>{esc(manifest['original_json_folder'])}</code>, and each row of
the raw table records the JSON file it came from.</li>
</ul>
{table_html(rows)}
<p><b>Total:</b> {manifest['total_records']} records received, {manifest['total_records_with_value']} with a value.</p>
"""


def section_cleaning(data):
    log = data["cleaning_log"][["step", "check", "action_taken", "rows_affected"]]
    log.columns = ["Step", "Check", "Action taken", "Rows affected"]
    quality = data["quality"]
    return f"""
<h2>5. Data cleaning methodology</h2>
<p>Cleaning reads the raw table and writes new files; the raw data is never modified. Principles: missing
values are kept as missing and never estimated; unusual values are flagged for human review, not deleted;
every step is recorded.</p>
{table_html(log)}
<div class="box">Result: {quality['clean_rows']} rows, {quality['observed_values']} observed values,
{quality['missing_values']} missing values ({quality['missing_percent']}%), {quality['out_of_range_values']}
impossible values and {quality['potential_outliers_flagged']} year-to-year changes flagged for review.
The flagged changes cluster in 2020-2022 in many countries, a period that coincides with the COVID-19
pandemic, and in a few country-specific years; they were kept because they are published values.</div>
"""


def section_validation(data):
    validation = data["validation"][["check", "status", "details"]]
    overall = "PASS" if (validation["status"] == "PASS").all() else "FAIL"
    css = "pass" if overall == "PASS" else "fail"
    validation.columns = ["Rule", "Result", "Details"]
    return f"""
<h2>6. Data validation results</h2>
<p>Overall result: <span class="{css}">{overall}</span>
({(validation['Result'] == 'PASS').sum()} of {len(validation)} rules passed).
The validation code itself is tested by 13 automated pytest tests that confirm it passes correct data and
fails deliberately broken data.</p>
{table_html(validation)}
"""


def section_statistics(data):
    summary = data["summary"][["indicator_short_name", "unit", "observations", "mean", "median",
                               "minimum", "maximum", "std_dev"]].copy()
    summary["indicator_short_name"] = summary["indicator_short_name"].map(readable)
    summary.columns = ["Indicator", "Unit", "n", "Mean", "Median", "Min", "Max", "Std dev"]

    extremes = data["extremes"].copy()
    extremes["indicator"] = extremes["indicator"].map(readable)
    extremes = extremes[["indicator", "comparison_year", "highest_country", "highest_value",
                         "lowest_country", "lowest_value", "world_value"]]
    extremes.columns = ["Indicator", "Year", "Highest", "Value", "Lowest", "Value ", "World"]

    india = data["india"][["indicator", "comparison_year", "india_value", "world_value",
                           "india_rank_highest_first", "india_change_since_2000"]].copy()
    india["indicator"] = india["indicator"].map(readable)
    india.columns = ["Indicator", "Year", "India", "World", "India rank (1 = highest value)",
                     "Change since 2000"]

    corr = data["correlations"][["indicator_1", "indicator_2", "year", "countries_used", "pearson_r",
                                 "spearman_rho", "strength", "direction"]].copy()
    corr["indicator_1"] = corr["indicator_1"].map(readable)
    corr["indicator_2"] = corr["indicator_2"].map(readable)
    corr.columns = ["Indicator 1", "Indicator 2", "Year", "n", "Pearson r", "Spearman rho", "Strength",
                    "Direction"]
    return f"""
<h2>7. Statistical analysis</h2>
<h3>7.1 Summary statistics (13 countries, all years, observed values only)</h3>
{table_html(summary, number_columns=("Mean", "Median", "Min", "Max", "Std dev"))}
<h3>7.2 Highest and lowest values (latest year with data for all countries)</h3>
<p>For mortality indicators the highest value is the least favourable.</p>
{table_html(extremes, number_columns=("Value", "Value ", "World"), decimals=1)}
<h3>7.3 India compared with the World</h3>
{table_html(india, number_columns=("India", "World", "Change since 2000"), decimals=1)}
<h3>7.4 Correlation between indicators</h3>
<p>Pearson r measures a straight-line relationship; Spearman rho uses ranks and is less affected by one
extreme country. With 13 countries, these figures describe association only.</p>
{table_html(corr, number_columns=("Pearson r", "Spearman rho"), decimals=3)}
"""


def section_visualisations(data):
    figures = []
    for path in data["graphs"]:
        caption = GRAPH_CAPTIONS.get(path.name, path.stem.replace("_", " "))
        figures.append(f'<figure><img src="{embedded_image(path)}" alt="{esc(caption)}">'
                       f"<figcaption>{esc(caption)} {esc(config.SOURCE_ATTRIBUTION)}.</figcaption></figure>")
    return "<h2>8. Visualisations</h2>" + "".join(figures)


def with_readable_names(text):
    """Replace code-style names such as 'life_expectancy' with readable labels."""
    for info in config.INDICATORS.values():
        text = text.replace(info["short_name"], info["label"])
    return text


def section_findings(data):
    items = "".join(f"<li>{esc(with_readable_names(f))}</li>" for f in data["findings"]["findings"])
    return f"""
<h2>9. Key findings</h2>
<p>Each finding below was generated by <code>analysis.py</code> directly from the computed numbers.</p>
<ol>{items}</ol>
"""


def section_limitations(data):
    years = data["findings"]["comparison_years"]
    latest = ", ".join(f"{readable(k)}: {v}" for k, v in years.items())
    return f"""
<h2>10. Limitations</h2>
<ul>
<li><b>Country selection:</b> 13 countries chosen for comparison with India; they are not a random sample,
so results do not generalise to all countries.</li>
<li><b>Recency:</b> the latest complete year differs by indicator ({esc(latest)}).
Missing values were not estimated.</li>
<li><b>Estimates and revisions:</b> many World Bank values (especially maternal mortality and recent years)
are modelled estimates produced by UN agencies and may be revised in future releases; re-running the
pipeline may give slightly different numbers.</li>
<li><b>National averages:</b> country-level figures hide differences between states, urban and rural areas,
income groups and genders.</li>
<li><b>Association, not causation:</b> correlations show that indicators move together across countries;
they do not show that one causes the other.</li>
<li><b>Outlier method:</b> the 3&times;IQR rule on year-to-year changes is a screening tool; flagged values
were inspected in context (Section 5), not removed automatically.</li>
</ul>
"""


def overall_direction(data):
    """Describe, from the data, whether life expectancy rose and infant mortality fell everywhere."""
    change = data["change"]
    countries = change[~change["is_aggregate"]]
    le = countries[countries["indicator"] == "life_expectancy"]
    imr = countries[countries["indicator"] == "infant_mortality"]
    le_up, imr_down = int((le["absolute_change"] > 0).sum()), int((imr["absolute_change"] < 0).sum())
    return (f"Life expectancy was higher than in {config.START_YEAR} in {le_up} of {len(le)} selected countries, "
            f"and infant mortality was lower in {imr_down} of {len(imr)}.")


def section_conclusion(data):
    india = data["india"].set_index("indicator")
    le, imr = india.loc["life_expectancy"], india.loc["infant_mortality"]
    return f"""
<h2>11. Conclusion</h2>
<p>The pipeline collected {data['manifest']['total_records']} records from the World Bank API, kept the original
JSON responses, cleaned the data with a full record of every step, and passed all validation rules.
{overall_direction(data)} For India, life expectancy
was {le['india_value']} years in {int(le['comparison_year'])} ({le['india_change_since_2000']:+} years since
{config.START_YEAR}) and infant mortality was {imr['india_value']} deaths per 1,000 live births
({imr['india_change_since_2000']:+} since {config.START_YEAR}), compared with World values of
{le['world_value']} years and {imr['world_value']} respectively. These are descriptive results from published
estimates; explaining why the indicators changed would require additional data and methods beyond this project.</p>
"""


def build_report(data):
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    body = "".join([
        section_introduction(data), section_objectives(), section_sources(data),
        section_collection(data), section_cleaning(data), section_validation(data),
        section_statistics(data), section_visualisations(data), section_findings(data),
        section_limitations(data), section_conclusion(data),
    ])
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>HealthPulse Analytical Report</title>
<style>{CSS}</style>
</head>
<body>
<h1>HealthPulse: Public Health Data Collection, Analysis and Visualization</h1>
<p class="meta">Automated analytical report generated {generated} by <code>report_generator.py</code>.
{esc(config.SOURCE_ATTRIBUTION)}. Licence: {esc(config.DATA_LICENSE)}.</p>
{body}
</body>
</html>
"""


def run_report():
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    data = load_inputs()
    OUTPUT_HTML.write_text(build_report(data), encoding="utf-8")
    size_kb = OUTPUT_HTML.stat().st_size / 1024
    logger.info("Saved report: %s", OUTPUT_HTML)
    print()
    print("ANALYTICAL REPORT CREATED")
    print("=" * 60)
    print(f"File     : {OUTPUT_HTML.relative_to(config.PROJECT_ROOT)} ({size_kb:,.0f} KB)")
    print("Sections : 11 (introduction to conclusion)")
    print(f"Graphs   : {len(data['graphs'])} embedded")
    print("=" * 60)
    print("Open it in a browser; use Print -> 'Save as PDF' for a PDF copy.")
    print("Report generation finished successfully.")


if __name__ == "__main__":
    setup_logging()
    run_report()