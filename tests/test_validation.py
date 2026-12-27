"""
test_validation.py
==================
Automatic tests for src/validation.py, run with pytest.

Idea: we build a small, PERFECT example dataset, check that validation
PASSES it, then deliberately break it in one way at a time and check that
validation FAILS it. If someone later changes validation.py and breaks a
rule, these tests will catch it.

NOTE: the example datasets below are artificial test data, made up only
to test the code. They are NOT real health statistics.

Run from the project root folder with:
    python -m pytest -v
"""

import numpy as np
import pandas as pd
import pytest

import config
from src.validation import validate_dataframe


@pytest.fixture
def valid_dataset():
    """A complete, correct artificial dataset: every country x indicator x year."""
    rows = []
    for country_code, country_name in config.COUNTRIES.items():
        for indicator_code, info in config.INDICATORS.items():
            for year in range(config.START_YEAR, config.END_YEAR + 1):
                # A safe test value halfway between the logical limits
                test_value = (info["valid_min"] + info["valid_max"]) / 2
                rows.append({
                    "country_iso3": country_code,
                    "country_name": country_name,
                    "indicator_code": indicator_code,
                    "indicator_short_name": info["short_name"],
                    "unit": info["unit"],
                    "year": year,
                    "value": test_value,
                    "value_status": "observed",
                })
    return pd.DataFrame(rows)


def get_status(results_table, check_name):
    """Find the PASS/FAIL status of one named check."""
    return results_table.loc[results_table["check"] == check_name, "status"].iloc[0]


def test_valid_dataset_passes(valid_dataset):
    overall, results = validate_dataframe(valid_dataset)
    assert overall == "PASS"
    assert (results["status"] == "PASS").all()


def test_missing_values_are_allowed(valid_dataset):
    """A missing value (labelled 'missing') is honest and must NOT fail validation."""
    valid_dataset.loc[0, "value"] = np.nan
    valid_dataset.loc[0, "value_status"] = "missing"
    overall, _ = validate_dataframe(valid_dataset)
    assert overall == "PASS"


def test_empty_dataset_fails(valid_dataset):
    overall, results = validate_dataframe(valid_dataset.iloc[0:0])
    assert overall == "FAIL"
    assert get_status(results, "Dataset is not empty") == "FAIL"


def test_missing_mandatory_column_fails(valid_dataset):
    overall, results = validate_dataframe(valid_dataset.drop(columns=["unit"]))
    assert overall == "FAIL"
    assert get_status(results, "Mandatory columns present") == "FAIL"


def test_duplicate_combination_fails(valid_dataset):
    with_duplicate = pd.concat([valid_dataset, valid_dataset.iloc[[0]]], ignore_index=True)
    overall, results = validate_dataframe(with_duplicate)
    assert overall == "FAIL"
    assert get_status(results, "No duplicate country-indicator-year") == "FAIL"


def test_invalid_year_fails(valid_dataset):
    valid_dataset.loc[0, "year"] = 1850
    overall, results = validate_dataframe(valid_dataset)
    assert overall == "FAIL"
    assert get_status(results, "Year values valid") == "FAIL"


def test_wrong_data_type_fails(valid_dataset):
    valid_dataset["value"] = valid_dataset["value"].astype(str)  # numbers stored as text
    overall, results = validate_dataframe(valid_dataset)
    assert overall == "FAIL"
    assert get_status(results, "Expected data types") == "FAIL"


def test_impossible_percentage_fails(valid_dataset):
    row = valid_dataset.index[valid_dataset["indicator_code"] == "SH.IMM.MEAS"][0]
    valid_dataset.loc[row, "value"] = 105.0  # a percentage above 100 is impossible
    overall, results = validate_dataframe(valid_dataset)
    assert overall == "FAIL"
    assert get_status(results, "Values within logical limits") == "FAIL"


def test_negative_mortality_fails(valid_dataset):
    row = valid_dataset.index[valid_dataset["indicator_code"] == "SP.DYN.IMRT.IN"][0]
    valid_dataset.loc[row, "value"] = -5.0
    overall, results = validate_dataframe(valid_dataset)
    assert overall == "FAIL"
    assert get_status(results, "Values within logical limits") == "FAIL"


def test_infinite_value_fails(valid_dataset):
    valid_dataset.loc[0, "value"] = np.inf
    overall, results = validate_dataframe(valid_dataset)
    assert overall == "FAIL"
    assert get_status(results, "Numerical values correct") == "FAIL"


def test_missing_country_identifier_fails(valid_dataset):
    valid_dataset.loc[0, "country_iso3"] = None
    overall, results = validate_dataframe(valid_dataset)
    assert overall == "FAIL"
    assert get_status(results, "Country identifiers valid") == "FAIL"


def test_unexpected_country_fails(valid_dataset):
    valid_dataset.loc[0, "country_iso3"] = "XXX"
    overall, results = validate_dataframe(valid_dataset)
    assert overall == "FAIL"
    assert get_status(results, "Country identifiers valid") == "FAIL"


def test_lost_rows_fail_completeness(valid_dataset):
    overall, results = validate_dataframe(valid_dataset.iloc[10:])  # first 10 rows lost
    assert overall == "FAIL"
    assert get_status(results, "All requested combinations present") == "FAIL"