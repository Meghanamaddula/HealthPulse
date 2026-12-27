"""
validation.py
=============
Module 4: Formal PASS/FAIL checks on the cleaned dataset.

Cleaning (data_cleaning.py) FIXES and FLAGS things.
Validation (this file) CHECKS the result against strict rules and gives a
clear verdict: if any rule fails, the dataset must not be used for analysis.

Input : data/processed/health_indicators_clean.csv
Output: data/processed/validation_report.csv

Run from the project root folder with:
    python -m src.validation
"""

import logging

import numpy as np
import pandas as pd

import config
from src.logging_setup import setup_logging

logger = logging.getLogger(__name__)

CLEAN_CSV = config.PROCESSED_DIR / "health_indicators_clean.csv"
VALIDATION_REPORT_CSV = config.PROCESSED_DIR / "validation_report.csv"

MANDATORY_COLUMNS = [
    "country_iso3", "country_name", "indicator_code", "indicator_short_name",
    "unit", "year", "value", "value_status",
]
KEY_COLUMNS = ["country_iso3", "indicator_code", "year"]


def make_result(check_name, passed, details, rows_failing=0):
    """Package the result of one check in a standard format."""
    return {
        "check": check_name,
        "status": "PASS" if passed else "FAIL",
        "rows_failing": int(rows_failing),
        "details": details,
    }


# ----------------------------------------------------------------------
# The validation rules. Each one returns a single result dictionary.
# ----------------------------------------------------------------------
def check_not_empty(df):
    """Rule 1: the dataset must contain at least one row."""
    return make_result("Dataset is not empty", len(df) > 0, f"{len(df)} rows found")


def check_mandatory_columns(df):
    """Rule 2: all columns needed for analysis must exist."""
    missing = [c for c in MANDATORY_COLUMNS if c not in df.columns]
    details = f"Missing columns: {missing}" if missing else "All mandatory columns present"
    return make_result("Mandatory columns present", not missing, details, len(missing))


def check_country_identifiers(df):
    """Rule 3: every row must have a country code and name, and the code must be expected."""
    missing_ids = df["country_iso3"].isna() | df["country_name"].isna()
    unexpected = ~df["country_iso3"].isin(list(config.COUNTRIES))
    failing = missing_ids | unexpected
    details = (f"{int(missing_ids.sum())} rows without a country identifier, "
               f"{int(unexpected.sum())} rows with an unexpected country code")
    return make_result("Country identifiers valid", not failing.any(), details, failing.sum())


def check_indicator_codes(df):
    """Rule 4: every indicator code must be one we requested, with a unit."""
    unknown = ~df["indicator_code"].isin(list(config.INDICATORS))
    no_unit = df["unit"].isna() | (df["unit"].astype(str).str.strip() == "")
    failing = unknown | no_unit
    details = f"{int(unknown.sum())} unknown indicator codes, {int(no_unit.sum())} rows without a unit"
    return make_result("Indicator codes and units valid", not failing.any(), details, failing.sum())


def check_data_types(df):
    """Rule 5: year must be a whole number type and value must be a numeric type."""
    year_ok = pd.api.types.is_integer_dtype(df["year"])
    value_ok = pd.api.types.is_numeric_dtype(df["value"]) and not pd.api.types.is_bool_dtype(df["value"])
    details = f"year dtype = {df['year'].dtype}, value dtype = {df['value'].dtype}"
    return make_result("Expected data types", year_ok and value_ok, details, 0 if (year_ok and value_ok) else len(df))


def check_years(df):
    """Rule 6: every year must be present and inside the requested range."""
    years = pd.to_numeric(df["year"], errors="coerce")
    invalid = years.isna() | ~years.between(config.START_YEAR, config.END_YEAR)
    details = (f"{int(invalid.sum())} rows outside {config.START_YEAR}-{config.END_YEAR} "
               f"or not a valid year")
    return make_result("Year values valid", not invalid.any(), details, invalid.sum())


def check_no_duplicates(df):
    """Rule 7: each country-indicator-year combination must appear only once."""
    duplicated = df.duplicated(subset=KEY_COLUMNS, keep=False)
    details = f"{int(duplicated.sum())} rows share a country-indicator-year with another row"
    return make_result("No duplicate country-indicator-year", not duplicated.any(), details, duplicated.sum())


def check_numeric_values(df):
    """Rule 8: values must be real finite numbers (no infinity), and status must match the value."""
    values = pd.to_numeric(df["value"], errors="coerce")
    infinite = np.isinf(values.fillna(0))
    status_mismatch = ((values.isna() & (df["value_status"] != "missing")) |
                       (values.notna() & (df["value_status"] != "observed")))
    failing = infinite | status_mismatch
    details = (f"{int(infinite.sum())} infinite values, "
               f"{int(status_mismatch.sum())} rows where value_status does not match the value")
    return make_result("Numerical values correct", not failing.any(), details, failing.sum())


def check_value_ranges(df):
    """Rule 9: observed values must lie inside the logical limits defined in config.py."""
    values = pd.to_numeric(df["value"], errors="coerce")
    valid_min = df["indicator_code"].map({c: i["valid_min"] for c, i in config.INDICATORS.items()})
    valid_max = df["indicator_code"].map({c: i["valid_max"] for c, i in config.INDICATORS.items()})
    impossible = values.notna() & ((values < valid_min) | (values > valid_max))
    examples = df.loc[impossible, ["country_iso3", "indicator_code", "year", "value"]].head(3)
    details = f"{int(impossible.sum())} impossible values"
    if impossible.any():
        details += f"; examples: {examples.to_dict(orient='records')}"
    return make_result("Values within logical limits", not impossible.any(), details, impossible.sum())


def check_completeness(df):
    """
    Rule 10: every requested country-indicator-year must have a row.

    A row whose value is missing is allowed (the World Bank simply has no data),
    but the row itself must exist, otherwise records were lost somewhere.
    """
    expected = len(config.COUNTRIES) * len(config.INDICATORS) * (config.END_YEAR - config.START_YEAR + 1)
    actual = len(df.drop_duplicates(subset=KEY_COLUMNS))
    details = f"{actual} of {expected} expected country-indicator-year rows present"
    return make_result("All requested combinations present", actual == expected, details, max(expected - actual, 0))


ALL_CHECKS = [
    check_country_identifiers,
    check_indicator_codes,
    check_data_types,
    check_years,
    check_no_duplicates,
    check_numeric_values,
    check_value_ranges,
    check_completeness,
]


def validate_dataframe(df):
    """
    Run every rule and return (overall_status, results_table).

    The first two rules (not empty, columns present) are run first: if they
    fail, the other rules cannot run meaningfully, so we stop there.
    """
    results = [check_not_empty(df), check_mandatory_columns(df)]
    if all(r["status"] == "PASS" for r in results):
        results.extend(check(df) for check in ALL_CHECKS)

    results_table = pd.DataFrame(results)
    overall = "PASS" if (results_table["status"] == "PASS").all() else "FAIL"
    return overall, results_table


def load_clean_data():
    if not CLEAN_CSV.exists():
        raise FileNotFoundError(f"{CLEAN_CSV} not found. Run: python -m src.data_cleaning")
    return pd.read_csv(CLEAN_CSV)


def run_validation():
    df = load_clean_data()
    overall, results_table = validate_dataframe(df)
    results_table.to_csv(VALIDATION_REPORT_CSV, index=False, encoding="utf-8")

    print()
    print("VALIDATION REPORT")
    print("=" * 78)
    for _, row in results_table.iterrows():
        print(f"[{row['status']}] {row['check']:<40} {row['details']}")
    print("=" * 78)
    print(f"OVERALL RESULT: {overall}  ({(results_table['status'] == 'PASS').sum()} of "
          f"{len(results_table)} checks passed)")
    print(f"Report saved: {VALIDATION_REPORT_CSV.relative_to(config.PROJECT_ROOT)}")

    if overall == "PASS":
        logger.info("Validation PASSED: dataset is ready for analysis")
    else:
        logger.error("Validation FAILED: fix the problems above before analysis")
    return overall, results_table


if __name__ == "__main__":
    setup_logging()
    overall_result, _ = run_validation()
    # Exit code 0 = success, 1 = failure. Other programs (like main.py) can check this.
    raise SystemExit(0 if overall_result == "PASS" else 1)