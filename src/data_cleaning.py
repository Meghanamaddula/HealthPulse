"""
data_cleaning.py
================
Module 3: Clean and prepare the raw World Bank data.

Input  (never modified):
    data/raw/health_indicators_raw.csv
    data/external/country_metadata.csv

Outputs (all new files in data/processed/):
    health_indicators_clean.csv     - cleaned data, one row per country-indicator-year
    health_indicators_analysis.csv  - analysis table, one row per country-year,
                                      one column per indicator
    cleaning_log.csv                - every cleaning step and how many rows it affected
    missing_values_detail.csv       - exactly which country-indicator-years are missing
    potential_outliers.csv          - unusual values flagged for review (NOT deleted)
    data_quality_report.json        - summary numbers used later in Excel and the report

Run from the project root folder with:
    python -m src.data_cleaning
"""

import json
import logging

import pandas as pd

import config
from src.logging_setup import setup_logging

logger = logging.getLogger(__name__)

RAW_CSV = config.RAW_DIR / "health_indicators_raw.csv"
COUNTRY_METADATA_CSV = config.EXTERNAL_DIR / "country_metadata.csv"

CLEAN_CSV = config.PROCESSED_DIR / "health_indicators_clean.csv"
ANALYSIS_CSV = config.PROCESSED_DIR / "health_indicators_analysis.csv"
CLEANING_LOG_CSV = config.PROCESSED_DIR / "cleaning_log.csv"
MISSING_DETAIL_CSV = config.PROCESSED_DIR / "missing_values_detail.csv"
OUTLIERS_CSV = config.PROCESSED_DIR / "potential_outliers.csv"
QUALITY_REPORT_JSON = config.PROCESSED_DIR / "data_quality_report.json"

KEY_COLUMNS = ["country_iso3", "indicator_code", "year"]


class CleaningLog:
    """Keeps a written record of every cleaning step (for traceability)."""

    def __init__(self):
        self.entries = []

    def add(self, step, action, rows_affected, reason):
        self.entries.append({
            "step": len(self.entries) + 1,
            "check": step,
            "action_taken": action,
            "rows_affected": int(rows_affected),
            "reason": reason,
        })
        logger.info("Step %d | %s | %s | rows affected: %d",
                    len(self.entries), step, action, rows_affected)

    def to_dataframe(self):
        return pd.DataFrame(self.entries)


# ----------------------------------------------------------------------
# Individual cleaning steps
# ----------------------------------------------------------------------
def load_raw_data():
    """Load the raw CSV with every column as text, so nothing is silently converted."""
    if not RAW_CSV.exists():
        raise FileNotFoundError(f"{RAW_CSV} not found. Run: python -m src.api_collection")
    raw = pd.read_csv(RAW_CSV, dtype=str)
    logger.info("Loaded raw data: %d rows, %d columns", len(raw), len(raw.columns))
    return raw


def standardise_column_names(df, log):
    """Make column names lower_case_with_underscores, with no extra spaces."""
    new_names = (
        df.columns.str.strip()
        .str.lower()
        .str.replace(r"[^a-z0-9]+", "_", regex=True)
        .str.strip("_")
    )
    changed = int((df.columns != new_names).sum())
    df = df.copy()
    df.columns = new_names
    log.add("Column names", "Standardised to snake_case" if changed else "Already standard; no change",
            changed, "Consistent names make code readable and prevent typing mistakes")
    return df


def strip_whitespace(df, log):
    """Remove spaces at the start/end of every text value."""
    df = df.copy()
    cells_changed = 0
    for column in df.columns:
        original = df[column]
        stripped = original.str.strip()
        # count only real changes (ignore missing values)
        cells_changed += int(((original != stripped) & original.notna()).sum())
        df[column] = stripped
    log.add("Whitespace", "Removed leading/trailing spaces from text", cells_changed,
            "'India ' and 'India' must be treated as the same country")
    return df


def check_country_identifiers(df, log):
    """Check country codes exist, are expected, and always have the same name."""
    missing_codes = int(df["country_iso3"].isna().sum())
    log.add("Missing country code", "Counted (none removed)", missing_codes,
            "Every observation must be linked to a country")

    unexpected = sorted(set(df["country_iso3"].dropna()) - set(config.COUNTRIES))
    unexpected_rows = int(df["country_iso3"].isin(unexpected).sum())
    log.add("Unexpected country codes",
            f"Found: {unexpected}" if unexpected else "None found", unexpected_rows,
            "Only the 14 countries in config.py were requested")

    # Inconsistent names: one code with several names, or a name that differs from config.py
    inconsistent_rows = 0
    for code, expected_name in config.COUNTRIES.items():
        names_found = set(df.loc[df["country_iso3"] == code, "country_name"].dropna())
        if names_found and names_found != {expected_name}:
            rows = int(((df["country_iso3"] == code) & (df["country_name"] != expected_name)).sum())
            inconsistent_rows += rows
            logger.warning("Country %s has names %s; standardising to '%s'", code, names_found, expected_name)
            df.loc[df["country_iso3"] == code, "country_name"] = expected_name
    log.add("Inconsistent country names",
            "Standardised to official World Bank name" if inconsistent_rows else "None found",
            inconsistent_rows, "Each country code must map to exactly one name")
    return df


def convert_data_types(df, log):
    """Convert year to integer and value to decimal number; count anything that fails."""
    df = df.copy()

    year_numeric = pd.to_numeric(df["year"], errors="coerce")
    bad_years = int((year_numeric.isna() & df["year"].notna()).sum())
    df["year"] = year_numeric.astype("Int64")
    log.add("Year data type", "Converted text to whole number (Int64)", bad_years,
            "Years arrive from the API as text, e.g. \"2024\"; rows_affected = values that could not be converted")

    value_numeric = pd.to_numeric(df["value"], errors="coerce")
    bad_values = int((value_numeric.isna() & df["value"].notna()).sum())
    df["value"] = value_numeric.astype("float64")
    log.add("Value data type", "Converted to decimal number (float64)", bad_values,
            "Calculations need numbers; rows_affected = non-numeric text that became missing")

    df["decimal"] = pd.to_numeric(df["decimal"], errors="coerce").astype("Int64")
    return df


def check_years(df, log):
    """Flag years outside the requested range (not expected, but checked)."""
    outside = ~df["year"].between(config.START_YEAR, config.END_YEAR)
    rows = int(outside.fillna(True).sum())
    log.add("Year range", f"Checked {config.START_YEAR}-{config.END_YEAR}", rows,
            "Only the requested years should be present")
    return df


def handle_duplicates(df, log):
    """Remove exact duplicate rows; report (never silently drop) conflicting duplicates."""
    # Exact duplicates ignoring the source file name and retrieval time
    compare_columns = [c for c in df.columns if c not in ("source_file", "retrieved_at_utc")]
    exact_dupes = df.duplicated(subset=compare_columns, keep="first")
    removed = int(exact_dupes.sum())
    df = df.loc[~exact_dupes].copy()
    log.add("Exact duplicate rows", "Removed (identical copies only)", removed,
            "An identical repeated row would be double-counted in averages")

    key_dupes = int(df.duplicated(subset=KEY_COLUMNS, keep=False).sum())
    log.add("Conflicting duplicates (same country-indicator-year)", "Counted, NOT removed", key_dupes,
            "Two different values for the same observation cannot be resolved automatically; "
            "validation will fail if any exist")
    return df


def add_indicator_information(df, log):
    """Add short indicator name and the correct unit from config.py; check names are consistent."""
    df = df.copy()
    names_per_code = df.groupby("indicator_code")["indicator_name"].nunique()
    inconsistent = int((names_per_code > 1).sum())
    log.add("Indicator names", "Checked one name per indicator code", inconsistent,
            "One code must always mean the same indicator")

    df["indicator_short_name"] = df["indicator_code"].map(
        {code: info["short_name"] for code, info in config.INDICATORS.items()})
    # The API's own "unit" field is empty for these indicators; the unit is part of
    # the official indicator name, e.g. "(per 1,000 live births)". We store it explicitly.
    empty_api_units = int(df["unit"].isna().sum())
    df["unit"] = df["indicator_code"].map(
        {code: info["unit"] for code, info in config.INDICATORS.items()})
    log.add("Units", "Filled unit column from official indicator definition", empty_api_units,
            "The API 'unit' field was empty; units are needed on every graph and table")
    return df


def mark_missing_values(df, log):
    """Label each row as observed or missing. Missing values are KEPT, never invented."""
    df = df.copy()
    df["value_status"] = df["value"].notna().map({True: "observed", False: "missing"})
    missing = df.loc[df["value"].isna(), ["country_iso3", "country_name", "indicator_code",
                                          "indicator_short_name", "year"]]
    missing = missing.sort_values(["indicator_code", "country_iso3", "year"])
    missing.to_csv(MISSING_DETAIL_CSV, index=False, encoding="utf-8")
    log.add("Missing values", "Kept as missing (no filling/imputation); listed in missing_values_detail.csv",
            len(missing), "Filling gaps with guessed numbers would create data the World Bank never published")
    return df


def flag_out_of_range(df, log):
    """Flag values that are impossible by definition (e.g. a percentage above 100)."""
    df = df.copy()
    valid_min = df["indicator_code"].map({c: i["valid_min"] for c, i in config.INDICATORS.items()})
    valid_max = df["indicator_code"].map({c: i["valid_max"] for c, i in config.INDICATORS.items()})
    df["flag_out_of_range"] = df["value"].notna() & ((df["value"] < valid_min) | (df["value"] > valid_max))
    rows = int(df["flag_out_of_range"].sum())
    log.add("Impossible values", "Flagged, not removed", rows,
            "Values outside logical limits indicate an error; validation will fail if any exist")
    return df


def flag_potential_outliers(df, log):
    """
    Flag unusual year-to-year jumps inside each country's own time series.

    Method: for each country and indicator, compute the change from the previous
    year. Within each indicator, a change is flagged if it lies outside
    Q1 - 3*IQR or Q3 + 3*IQR of all year-to-year changes for that indicator.
    Flagged values are KEPT. They are listed for a human to check.
    """
    df = df.sort_values(["indicator_code", "country_iso3", "year"]).copy()
    df["change_from_previous_year"] = (
        df.groupby(["indicator_code", "country_iso3"])["value"].diff().round(4))

    def iqr_limits(changes):
        q1, q3 = changes.quantile(0.25), changes.quantile(0.75)
        iqr = q3 - q1
        return q1 - 3 * iqr, q3 + 3 * iqr

    df["flag_potential_outlier"] = False
    for code in config.INDICATORS:
        in_indicator = df["indicator_code"] == code
        changes = df.loc[in_indicator, "change_from_previous_year"].dropna()
        if changes.empty:
            continue
        low, high = iqr_limits(changes)
        outside = in_indicator & ((df["change_from_previous_year"] < low) |
                                  (df["change_from_previous_year"] > high))
        df.loc[outside, "flag_potential_outlier"] = True

    flagged = df.loc[df["flag_potential_outlier"],
                     ["country_iso3", "country_name", "indicator_short_name", "year",
                      "value", "change_from_previous_year"]]
    flagged.to_csv(OUTLIERS_CSV, index=False, encoding="utf-8")
    log.add("Potential outliers (year-to-year jumps, 3xIQR)",
            "Flagged for review, NOT removed; listed in potential_outliers.csv", len(flagged),
            "Large jumps can be real events (e.g. pandemics) or data problems; a human must judge")
    return df


def add_country_information(df, log):
    """Add region and income group, and mark aggregates such as 'World'."""
    countries = pd.read_csv(COUNTRY_METADATA_CSV, dtype=str)
    trimmed = 0
    for column in ("region", "income_level"):
        stripped = countries[column].str.strip()
        trimmed += int((stripped != countries[column]).sum())
        countries[column] = stripped
    log.add("Region names (country metadata)", "Removed trailing spaces, e.g. 'Sub-Saharan Africa '",
            trimmed, "rows_affected = countries whose region/income text had extra spaces")

    df = df.merge(countries[["country_iso3", "region", "income_level"]], on="country_iso3", how="left")
    df["is_aggregate"] = df["country_iso3"].isin(config.AGGREGATE_CODES)
    unmatched = int(df["region"].isna().sum())
    log.add("Country metadata", "Added region, income level and is_aggregate",
            unmatched, "rows_affected = rows with no matching country metadata (should be 0)")
    return df


# ----------------------------------------------------------------------
# Outputs
# ----------------------------------------------------------------------
def build_analysis_table(clean):
    """Reshape to one row per country-year with one column per indicator (wide format)."""
    wide = clean.pivot_table(
        index=["country_iso3", "country_name", "region", "income_level", "is_aggregate", "year"],
        columns="indicator_short_name",
        values="value",
        aggfunc="first",   # exactly one value per cell; conflicting duplicates are caught by validation
        dropna=False,
    ).reset_index()
    wide.columns.name = None
    ordered_indicators = [info["short_name"] for info in config.INDICATORS.values()]
    fixed_columns = ["country_iso3", "country_name", "region", "income_level", "is_aggregate", "year"]
    wide = wide[fixed_columns + ordered_indicators]
    # pivot_table with dropna=False can create country/year combinations that never existed
    wide = wide.dropna(subset=ordered_indicators, how="all")
    return wide.sort_values(["country_iso3", "year"]).reset_index(drop=True)


def build_quality_report(raw, clean, log_table):
    """Summary numbers about data quality, saved as JSON for Excel and the report."""
    missing_by_indicator = (
        clean.groupby("indicator_code")["value"].apply(lambda s: int(s.isna().sum())).to_dict())
    missing_by_country = (
        clean.groupby("country_iso3")["value"].apply(lambda s: int(s.isna().sum())))
    missing_by_country = {k: int(v) for k, v in missing_by_country.items() if v > 0}
    latest_year = (clean.dropna(subset=["value"]).groupby("indicator_code")["year"].max()
                   .astype(int).to_dict())
    return {
        "raw_rows": len(raw),
        "clean_rows": len(clean),
        "observed_values": int(clean["value"].notna().sum()),
        "missing_values": int(clean["value"].isna().sum()),
        "missing_percent": round(100 * clean["value"].isna().mean(), 2),
        "missing_by_indicator": missing_by_indicator,
        "missing_by_country": missing_by_country,
        "latest_year_with_data_by_indicator": latest_year,
        "out_of_range_values": int(clean["flag_out_of_range"].sum()),
        "potential_outliers_flagged": int(clean["flag_potential_outlier"].sum()),
        "cleaning_steps": len(log_table),
    }


def run_cleaning():
    config.ensure_directories()
    log = CleaningLog()

    raw = load_raw_data()
    df = standardise_column_names(raw, log)
    df = strip_whitespace(df, log)
    df = check_country_identifiers(df, log)
    df = convert_data_types(df, log)
    df = check_years(df, log)
    df = handle_duplicates(df, log)
    df = add_indicator_information(df, log)
    df = mark_missing_values(df, log)
    df = flag_out_of_range(df, log)
    df = flag_potential_outliers(df, log)
    df = add_country_information(df, log)

    column_order = [
        "country_iso3", "country_iso2", "country_name", "region", "income_level", "is_aggregate",
        "indicator_code", "indicator_short_name", "indicator_name", "unit", "year", "value",
        "value_status", "flag_out_of_range", "flag_potential_outlier", "change_from_previous_year",
        "obs_status", "decimal", "source_file", "retrieved_at_utc",
    ]
    clean = df[column_order].sort_values(KEY_COLUMNS).reset_index(drop=True)
    clean.to_csv(CLEAN_CSV, index=False, encoding="utf-8")

    analysis = build_analysis_table(clean)
    analysis.to_csv(ANALYSIS_CSV, index=False, encoding="utf-8")

    log_table = log.to_dataframe()
    log_table.to_csv(CLEANING_LOG_CSV, index=False, encoding="utf-8")

    report = build_quality_report(raw, clean, log_table)
    QUALITY_REPORT_JSON.write_text(json.dumps(report, indent=2), encoding="utf-8")

    logger.info("Saved cleaned data (%d rows): %s", len(clean), CLEAN_CSV)
    logger.info("Saved analysis table (%d rows): %s", len(analysis), ANALYSIS_CSV)
    print_summary(report, analysis)
    return clean


def print_summary(report, analysis):
    print()
    print("CLEANING SUMMARY")
    print("=" * 60)
    print(f"Raw rows                 : {report['raw_rows']}")
    print(f"Clean rows               : {report['clean_rows']}")
    print(f"Observed values          : {report['observed_values']}")
    print(f"Missing values (kept)    : {report['missing_values']} ({report['missing_percent']}%)")
    print(f"Impossible values        : {report['out_of_range_values']}")
    print(f"Potential outliers (kept): {report['potential_outliers_flagged']}")
    print("Latest year with data:")
    for code, year in report["latest_year_with_data_by_indicator"].items():
        print(f"    {code:<18} {year}")
    print(f"Analysis table           : {len(analysis)} rows x {len(analysis.columns)} columns")
    print("=" * 60)
    print("Files saved in data/processed/:")
    for path in (CLEAN_CSV, ANALYSIS_CSV, CLEANING_LOG_CSV, MISSING_DETAIL_CSV,
                 OUTLIERS_CSV, QUALITY_REPORT_JSON):
        print(f"    {path.name}")
    print("Cleaning finished successfully.")


if __name__ == "__main__":
    setup_logging()
    run_cleaning()