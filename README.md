# HealthPulse: Public Health Data Collection, Analysis and Visualization System

> **A self-built personal learning project.** I made it to learn Python, APIs, JSON and data analysis
> from scratch. It is not a client, commercial or production system.

A Python pipeline that collects public health indicators from the **World Bank Open Data API**,
processes the JSON responses, cleans and validates the data, analyses it, and produces
graphs, an Excel dashboard with native charts, and an automated analytical report.

**Focus:** India compared with its South Asian neighbours, other large emerging economies,
high-income countries and the World average, 2000–2024.

---

## What the pipeline does

```
World Bank API ──► raw JSON (kept unchanged) ──► raw CSV ──► cleaning ──► validation (PASS/FAIL)
                                                                              │
          report (HTML/PDF) ◄── Excel dashboard ◄── 7 graphs ◄── analysis ◄──┘
```

| Step | Module | Output |
|---|---|---|
| 1. Collection | `src/api_collection.py` | `data/raw/api_responses/run_<timestamp>/*.json`, `data/raw/health_indicators_raw.csv`, `collection_manifest.json` |
| 2. Cleaning | `src/data_cleaning.py` | `data/processed/health_indicators_clean.csv`, `cleaning_log.csv`, `missing_values_detail.csv`, `potential_outliers.csv` |
| 3. Validation | `src/validation.py` | `data/processed/validation_report.csv` (10 rules) |
| 4. Analysis | `src/analysis.py` | `data/processed/analysis/*.csv`, `key_findings.json` |
| 5. Graphs | `src/visualization.py` | `outputs/graphs/01–07_*.png` (200 dpi) |
| 6. Excel | `src/excel_dashboard.py` | `outputs/excel/HealthPulse_Dashboard.xlsx` (6 sheets, 4 native charts) |
| 7. Report | `src/report_generator.py` | `outputs/reports/HealthPulse_Report.html` (11 sections; save as PDF from a browser) |

`main.py` runs all steps in order and **stops before analysis if validation fails**.

---

## Data

- **Source:** World Bank, World Development Indicators, via `https://api.worldbank.org/v2`
- **Licence of the data:** Creative Commons Attribution 4.0 (CC BY 4.0)
- **Countries (13 + World):** India, Bangladesh, Pakistan, Sri Lanka, Nepal, China, Indonesia, Brazil,
  South Africa, Nigeria, United States, United Kingdom, Japan, and the World aggregate
- **Years:** 2000–2024 (2,100 requested country–indicator–year values; 27 not published by the World Bank)

| Indicator code | Indicator | Unit |
|---|---|---|
| `SP.DYN.LE00.IN` | Life expectancy at birth | years |
| `SP.DYN.IMRT.IN` | Infant mortality rate | deaths per 1,000 live births |
| `SH.DYN.MORT` | Under-five mortality rate | deaths per 1,000 live births |
| `SH.STA.MMRT` | Maternal mortality ratio (modelled estimate) | deaths per 100,000 live births |
| `SH.XPD.CHEX.GD.ZS` | Current health expenditure | % of GDP |
| `SH.IMM.MEAS` | Measles immunization | % of children aged 12–23 months |

Only public, aggregate country-level data is used. No personal or patient data is collected.

---

## How to run

Requirements: Python 3.12+ (developed with Python 3.14 on Windows 11).

```powershell
# 1. Create and activate a virtual environment
python -m venv .venv
.venv\Scripts\Activate.ps1

# 2. Install the pinned libraries
pip install -r requirements.txt

# 3a. Run everything, downloading fresh data from the API
python main.py

# 3b. Or reuse the data already in data/raw (offline, reproducible)
python main.py --skip-collection

# Run the automated tests for the validation rules
python -m pytest -v
```

Each module can also be run on its own, e.g. `python -m src.analysis`.

---

## Key results (data retrieved 26 December 2026)

Values are World Bank published estimates; comparisons use the latest year with data for all
selected countries (2024, or 2023 for maternal mortality and health expenditure).

- Life expectancy was higher in 2024 than in 2000 in **all 13** selected countries;
  India: 72.2 years (World 73.5), +9.5 years since 2000.
- Infant mortality was lower in 2024 than in 2000 in **all 13** countries;
  India: 66.3 → 23.3 deaths per 1,000 live births (−64.9%), below the World value of 27.7.
- Across the 13 countries, life expectancy and infant mortality are strongly negatively correlated
  (Pearson r = −0.92, Spearman ρ = −0.90). This is an association, not evidence of causation.
- Life expectancy was lower in 2021 than in 2019 in 10 of 13 countries, a period that coincides with
  the COVID-19 pandemic.

Re-running the collection later may give slightly different numbers if the World Bank revises its estimates.

---

## Methodology highlights

- **Raw data is never overwritten:** every API run is saved in its own timestamped folder, and every
  raw row records the JSON file it came from.
- **Robust collection:** pagination, timeouts, retries with increasing waits for temporary errors,
  detection of World Bank error messages, and a completeness check against the API's reported total.
- **No imputation:** missing values stay missing and are listed individually.
- **Flag, don't delete:** impossible values and unusual year-to-year changes (3×IQR rule) are flagged
  for review; 66 changes were flagged and kept as published values.
- **Validation as a gate:** 10 PASS/FAIL rules; the validation code itself is covered by 13 pytest tests.
- **Honest graphs:** bars start at zero, units and years on every chart, source line on every chart,
  correlation charts state that correlation is not causation.

## Limitations

- 13 purposively selected countries, not a random sample.
- Recent values (especially maternal mortality) are modelled estimates and may be revised.
- National averages hide differences within countries (states, urban/rural, income, gender).
- Correlations across 13 countries describe association only.

---

## Project structure

```
HealthPulse/
├── main.py                  # runs the whole pipeline
├── config.py                # all settings: countries, indicators, paths, API settings
├── requirements.txt         # pinned library versions
├── src/                     # one module per pipeline step
├── tests/test_validation.py # 13 automated tests
├── data/
│   ├── raw/                 # original API responses and raw table (never modified)
│   ├── processed/           # cleaned data, logs, validation and analysis results
│   └── external/            # indicator and country metadata from the API
├── notebooks/               # exploratory analysis notebook
└── outputs/                 # graphs, Excel dashboard, report
```

## Tools

Python · requests · pandas · NumPy · Matplotlib · Seaborn · OpenPyXL · pytest

## About this project

HealthPulse is a self-built learning project by Meghana Maddula, a final-year Data Science student.
I built it step by step to learn how a real data pipeline works, from calling an API to writing a report.
I used an AI assistant (Claude) as a guide while learning. I ran, tested and checked every step myself
and can explain how each part works.

## Licence

Code: MIT Licence (see `LICENSE`). Data: © World Bank, CC BY 4.0.

Contact: [github.com/Meghanamaddula](https://github.com/Meghanamaddula)