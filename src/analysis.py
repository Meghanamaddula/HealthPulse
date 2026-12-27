"""
analysis.py
===========
Module 5: Exploratory Data Analysis (EDA) with Pandas and NumPy.

Input : data/processed/health_indicators_clean.csv   (validated long table)
        data/processed/health_indicators_analysis.csv (wide table)
Output: data/processed/analysis/*.csv  - result tables
        data/processed/analysis/key_findings.json - findings written from the numbers

Rules followed here:
  * Only observed values are used. Missing values are left out, never filled in.
  * "World" is an aggregate: it is shown as a benchmark but excluded from
    country rankings and country statistics.
  * Comparisons between countries use the LATEST YEAR IN WHICH ALL COUNTRIES
    HAVE DATA for that indicator, so every country is compared on the same year.
  * Correlation describes how two indicators move together. It does NOT prove
    that one causes the other.

Run from the project root folder with:
    python -m src.analysis
"""

import json
import logging

import numpy as np
import pandas as pd

import config
from src.logging_setup import setup_logging

logger = logging.getLogger(__name__)

CLEAN_CSV = config.PROCESSED_DIR / "health_indicators_clean.csv"
ANALYSIS_CSV = config.PROCESSED_DIR / "health_indicators_analysis.csv"
ANALYSIS_DIR = config.PROCESSED_DIR / "analysis"

SHORT_TO_CODE = {info["short_name"]: code for code, info in config.INDICATORS.items()}
INDICATOR_ORDER = [info["short_name"] for info in config.INDICATORS.values()]
FOCUS_COUNTRY = "IND"


def load_data():
    for path in (CLEAN_CSV, ANALYSIS_CSV):
        if not path.exists():
            raise FileNotFoundError(f"{path} not found. Run: python -m src.data_cleaning")
    long_table = pd.read_csv(CLEAN_CSV)
    wide_table = pd.read_csv(ANALYSIS_CSV)
    observed = long_table[long_table["value"].notna()].copy()
    logger.info("Loaded %d observed values (%d missing values left out)",
                len(observed), long_table["value"].isna().sum())
    return long_table, observed, wide_table


def label(short_name):
    """Readable label with unit, e.g. 'Life expectancy at birth (years)'."""
    info = config.INDICATORS[SHORT_TO_CODE[short_name]]
    return f"{info['label']} ({info['unit']})"


# ----------------------------------------------------------------------
# 1. Overall statistical summary
# ----------------------------------------------------------------------
def overall_summary(observed):
    """Mean, median, min, max, standard deviation per indicator (countries only, all years)."""
    countries_only = observed[~observed["is_aggregate"]]
    summary = (countries_only.groupby("indicator_short_name")["value"]
               .agg(observations="count", mean="mean", median="median",
                    minimum="min", maximum="max", std_dev="std")
               .reindex(INDICATOR_ORDER))
    summary.insert(0, "unit", [config.INDICATORS[SHORT_TO_CODE[s]]["unit"] for s in summary.index])
    years = countries_only.groupby("indicator_short_name")["year"].agg(["min", "max"]).reindex(INDICATOR_ORDER)
    summary["first_year"] = years["min"]
    summary["last_year"] = years["max"]
    return summary.round(2).reset_index()


# ----------------------------------------------------------------------
# 2. Comparison year: latest year where every country has data
# ----------------------------------------------------------------------
def latest_common_years(observed):
    """For each indicator, the latest year in which ALL non-aggregate countries have a value."""
    countries_only = observed[~observed["is_aggregate"]]
    n_countries = countries_only["country_iso3"].nunique()
    counts = countries_only.groupby(["indicator_short_name", "year"])["country_iso3"].nunique()
    complete = counts[counts == n_countries].reset_index()
    return complete.groupby("indicator_short_name")["year"].max().to_dict()


# ----------------------------------------------------------------------
# 3. Country-wise comparison and rankings
# ----------------------------------------------------------------------
def country_comparison(observed, common_years):
    """Each country's value in the comparison year, with its rank (1 = highest value)."""
    rows = []
    for short_name in INDICATOR_ORDER:
        year = common_years[short_name]
        snapshot = observed[(observed["indicator_short_name"] == short_name) & (observed["year"] == year)]
        countries = snapshot[~snapshot["is_aggregate"]].copy()
        countries["rank_highest_first"] = countries["value"].rank(ascending=False, method="min").astype(int)
        countries = pd.concat([countries, snapshot[snapshot["is_aggregate"]]])  # add World as benchmark
        for _, r in countries.iterrows():
            rows.append({
                "indicator": short_name,
                "unit": r["unit"],
                "comparison_year": year,
                "country_iso3": r["country_iso3"],
                "country_name": r["country_name"],
                "value": round(r["value"], 2),
                "rank_highest_first": r.get("rank_highest_first", np.nan) if not r["is_aggregate"] else np.nan,
                "is_aggregate": r["is_aggregate"],
            })
    table = pd.DataFrame(rows)
    table["rank_highest_first"] = table["rank_highest_first"].astype("Int64")
    return table.sort_values(["indicator", "is_aggregate", "rank_highest_first"]).reset_index(drop=True)


def highest_and_lowest(comparison):
    """Highest and lowest country per indicator in the comparison year."""
    rows = []
    countries = comparison[~comparison["is_aggregate"]]
    for short_name in INDICATOR_ORDER:
        part = countries[countries["indicator"] == short_name]
        top = part.loc[part["value"].idxmax()]
        bottom = part.loc[part["value"].idxmin()]
        world = comparison[(comparison["indicator"] == short_name) & comparison["is_aggregate"]]
        rows.append({
            "indicator": short_name,
            "unit": top["unit"],
            "comparison_year": top["comparison_year"],
            "highest_country": top["country_name"],
            "highest_value": top["value"],
            "lowest_country": bottom["country_name"],
            "lowest_value": bottom["value"],
            "world_value": world["value"].iloc[0] if not world.empty else np.nan,
        })
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------
# 4. Year-wise comparison and trends over time
# ----------------------------------------------------------------------
def yearly_trends(observed):
    """Per year: median, minimum and maximum across countries, plus the World value."""
    countries_only = observed[~observed["is_aggregate"]]
    stats = (countries_only.groupby(["indicator_short_name", "year"])["value"]
             .agg(countries_reporting="count", median="median", minimum="min", maximum="max")
             .reset_index())
    world = observed[observed["is_aggregate"]][["indicator_short_name", "year", "value"]]
    world = world.rename(columns={"value": "world_value"})
    trends = stats.merge(world, on=["indicator_short_name", "year"], how="left")
    return trends.round(2).rename(columns={"indicator_short_name": "indicator"})


def change_over_time(observed, common_years):
    """Change from START_YEAR to the comparison year, for every country and World."""
    rows = []
    for short_name in INDICATOR_ORDER:
        end_year = common_years[short_name]
        part = observed[observed["indicator_short_name"] == short_name]
        start = part[part["year"] == config.START_YEAR].set_index("country_iso3")
        end = part[part["year"] == end_year].set_index("country_iso3")
        for code in start.index.intersection(end.index):
            start_value, end_value = start.loc[code, "value"], end.loc[code, "value"]
            rows.append({
                "indicator": short_name,
                "unit": end.loc[code, "unit"],
                "country_iso3": code,
                "country_name": end.loc[code, "country_name"],
                "is_aggregate": bool(end.loc[code, "is_aggregate"]),
                "start_year": config.START_YEAR,
                "start_value": round(start_value, 2),
                "end_year": end_year,
                "end_value": round(end_value, 2),
                "absolute_change": round(end_value - start_value, 2),
                "percent_change": round(100 * (end_value - start_value) / start_value, 1)
                if start_value != 0 else np.nan,
            })
    return pd.DataFrame(rows)


def covid_period_change(observed):
    """Life expectancy in 2019 vs 2021 (the pandemic years) for each country."""
    life = observed[observed["indicator_short_name"] == "life_expectancy"]
    pivot = life.pivot_table(index=["country_iso3", "country_name"], columns="year", values="value")
    if not {2019, 2021}.issubset(pivot.columns):
        return pd.DataFrame()
    result = pd.DataFrame({
        "value_2019": pivot[2019],
        "value_2021": pivot[2021],
        "change_2019_to_2021": pivot[2021] - pivot[2019],
    }).round(2).reset_index()
    return result.sort_values("change_2019_to_2021")


# ----------------------------------------------------------------------
# 5. Relationships between indicators
# ----------------------------------------------------------------------
def correlations(wide, common_years):
    """
    Pearson and Spearman correlation between pairs of indicators, using countries
    in one year (the latest year where both indicators are complete).

    Pearson  = strength of a straight-line relationship.
    Spearman = strength of a "when one goes up, does the other go up?" relationship,
               based on ranks; less affected by extreme values.
    With only ~13 countries, these are descriptive, not proof of anything.
    """
    countries = wide[~wide["is_aggregate"]]
    rows = []
    for i, first in enumerate(INDICATOR_ORDER):
        for second in INDICATOR_ORDER[i + 1:]:
            year = min(common_years[first], common_years[second])
            pair = countries[countries["year"] == year][[first, second]].dropna()
            if len(pair) < 3:
                continue
            rows.append({
                "indicator_1": first,
                "indicator_2": second,
                "year": year,
                "countries_used": len(pair),
                "pearson_r": round(pair[first].corr(pair[second], method="pearson"), 3),
                # Spearman = Pearson correlation of the RANKS (computed this way so we
                # do not need the extra SciPy library)
                "spearman_rho": round(pair[first].rank().corr(pair[second].rank()), 3),
            })
    table = pd.DataFrame(rows)
    table["strength"] = pd.cut(table["pearson_r"].abs(), bins=[0, 0.3, 0.7, 1.0001],
                               labels=["weak", "moderate", "strong"], include_lowest=True)
    table["direction"] = np.where(table["pearson_r"] >= 0, "positive", "negative")
    return table


# ----------------------------------------------------------------------
# 6. India focus (INSA is an Indian science-policy body)
# ----------------------------------------------------------------------
def india_comparison(comparison, change):
    """India's value, rank and change for each indicator, next to the World benchmark."""
    rows = []
    n_countries = comparison.loc[~comparison["is_aggregate"], "country_iso3"].nunique()
    for short_name in INDICATOR_ORDER:
        part = comparison[comparison["indicator"] == short_name]
        india = part[part["country_iso3"] == FOCUS_COUNTRY].iloc[0]
        world = part[part["is_aggregate"]]
        india_change = change[(change["indicator"] == short_name) & (change["country_iso3"] == FOCUS_COUNTRY)]
        rows.append({
            "indicator": short_name,
            "unit": india["unit"],
            "comparison_year": india["comparison_year"],
            "india_value": india["value"],
            "world_value": world["value"].iloc[0] if not world.empty else np.nan,
            "india_rank_highest_first": f"{india['rank_highest_first']} of {n_countries}",
            "india_value_2000": india_change["start_value"].iloc[0] if not india_change.empty else np.nan,
            "india_change_since_2000": india_change["absolute_change"].iloc[0] if not india_change.empty else np.nan,
            "india_percent_change_since_2000": india_change["percent_change"].iloc[0]
            if not india_change.empty else np.nan,
        })
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------
# 7. Key findings, written directly from the computed numbers
# ----------------------------------------------------------------------
def write_key_findings(extremes, india, change, corr, covid, coverage_note):
    findings = []

    def ext(short_name):
        return extremes[extremes["indicator"] == short_name].iloc[0]

    le, imr = ext("life_expectancy"), ext("infant_mortality")
    findings.append(
        f"In {le['comparison_year']}, life expectancy at birth ranged from {le['lowest_value']} years "
        f"({le['lowest_country']}) to {le['highest_value']} years ({le['highest_country']}); "
        f"the World value was {le['world_value']} years.")
    findings.append(
        f"In {imr['comparison_year']}, infant mortality ranged from {imr['lowest_value']} "
        f"({imr['lowest_country']}) to {imr['highest_value']} ({imr['highest_country']}) deaths per "
        f"1,000 live births; the World value was {imr['world_value']}.")

    india_le = india[india["indicator"] == "life_expectancy"].iloc[0]
    india_imr = india[india["indicator"] == "infant_mortality"].iloc[0]
    findings.append(
        f"India's life expectancy was {india_le['india_value']} years in {india_le['comparison_year']} "
        f"(rank {india_le['india_rank_highest_first']} among the selected countries), "
        f"{india_le['india_change_since_2000']:+} years since {config.START_YEAR}.")
    findings.append(
        f"India's infant mortality fell from {india_imr['india_value_2000']} to {india_imr['india_value']} "
        f"deaths per 1,000 live births between {config.START_YEAR} and {india_imr['comparison_year']} "
        f"({india_imr['india_percent_change_since_2000']}%).")

    imr_change = change[(change["indicator"] == "infant_mortality") & (~change["is_aggregate"])]
    biggest = imr_change.loc[imr_change["percent_change"].idxmin()]
    smallest = imr_change.loc[imr_change["percent_change"].idxmax()]
    findings.append(
        f"Every selected country recorded lower infant mortality in {biggest['end_year']} than in "
        f"{config.START_YEAR}: the largest relative fall was in {biggest['country_name']} "
        f"({biggest['percent_change']}%) and the smallest in {smallest['country_name']} "
        f"({smallest['percent_change']}%)."
        if (imr_change["absolute_change"] < 0).all() else
        f"Infant mortality did not fall in every selected country between {config.START_YEAR} and "
        f"{biggest['end_year']}; see change_over_time.csv.")

    pair = corr[(corr["indicator_1"] == "life_expectancy") & (corr["indicator_2"] == "infant_mortality")]
    if not pair.empty:
        p = pair.iloc[0]
        findings.append(
            f"Across {p['countries_used']} countries in {p['year']}, life expectancy and infant mortality "
            f"show a {p['strength']} {p['direction']} correlation (Pearson r = {p['pearson_r']}, "
            f"Spearman rho = {p['spearman_rho']}). This shows the two move together; it does not "
            f"show that one causes the other.")

    if not covid.empty:
        countries_covid = covid[covid["country_iso3"] != "WLD"]
        fell = countries_covid[countries_covid["change_2019_to_2021"] < 0]
        largest = countries_covid.iloc[0]
        findings.append(
            f"Life expectancy was lower in 2021 than in 2019 in {len(fell)} of {len(countries_covid)} "
            f"selected countries, a period that coincides with the COVID-19 pandemic; the largest fall "
            f"was in {largest['country_name']} ({largest['change_2019_to_2021']} years).")

    findings.append(coverage_note)
    return findings


def save_table(table, file_name):
    path = ANALYSIS_DIR / file_name
    table.to_csv(path, index=False, encoding="utf-8")
    logger.info("Saved %s (%d rows)", file_name, len(table))
    return path


def run_analysis():
    ANALYSIS_DIR.mkdir(parents=True, exist_ok=True)
    long_table, observed, wide = load_data()

    common_years = latest_common_years(observed)
    summary = overall_summary(observed)
    comparison = country_comparison(observed, common_years)
    extremes = highest_and_lowest(comparison)
    trends = yearly_trends(observed)
    change = change_over_time(observed, common_years)
    covid = covid_period_change(observed)
    corr = correlations(wide, common_years)
    india = india_comparison(comparison, change)

    coverage_note = (
        "Comparison years differ by indicator because the most recent data is not yet available for "
        "every country: " + ", ".join(f"{k} = {v}" for k, v in common_years.items()) +
        f". {int(long_table['value'].isna().sum())} of {len(long_table)} requested values were missing "
        "in the World Bank data and were left out, not estimated.")
    findings = write_key_findings(extremes, india, change, corr, covid, coverage_note)

    save_table(summary, "summary_statistics.csv")
    save_table(comparison, "country_comparison.csv")
    save_table(extremes, "highest_lowest.csv")
    save_table(trends, "yearly_trends.csv")
    save_table(change, "change_over_time.csv")
    save_table(covid, "life_expectancy_2019_2021.csv")
    save_table(corr, "correlations.csv")
    save_table(india, "india_comparison.csv")
    (ANALYSIS_DIR / "key_findings.json").write_text(
        json.dumps({"comparison_years": common_years, "findings": findings}, indent=2), encoding="utf-8")

    print_results(summary, extremes, india, findings)


def print_results(summary, extremes, india, findings):
    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 20)
    print("\n1. OVERALL STATISTICS (13 countries, all years, observed values only)")
    print(summary[["indicator_short_name", "unit", "observations", "mean", "median",
                   "minimum", "maximum", "std_dev"]].to_string(index=False))
    print("\n2. HIGHEST AND LOWEST (latest year where all countries have data)")
    print(extremes.to_string(index=False))
    print("\n3. INDIA COMPARED WITH THE WORLD")
    print(india[["indicator", "comparison_year", "india_value", "world_value",
                 "india_rank_highest_first", "india_change_since_2000"]].to_string(index=False))
    print("\n4. KEY FINDINGS")
    for number, finding in enumerate(findings, start=1):
        print(f"  {number}. {finding}")
    print(f"\nAll result tables saved in: {ANALYSIS_DIR.relative_to(config.PROJECT_ROOT)}")
    print("Analysis finished successfully.")


if __name__ == "__main__":
    setup_logging()
    run_analysis()