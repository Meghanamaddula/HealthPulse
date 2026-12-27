"""
config.py
=========
Central settings for the HealthPulse project.

Every other Python file in this project imports its settings from here.
This means folder locations, the API address, the list of countries and
the list of health indicators are written in ONE place only. If we want
to add a country or change the years, we change this file and nothing else.

Run this file directly to check the settings and create the project folders:
    python config.py
"""

from pathlib import Path

# ----------------------------------------------------------------------
# 1. PROJECT FOLDERS
# ----------------------------------------------------------------------
# Path(__file__) = the location of this config.py file.
# .resolve()     = turn it into a full path, e.g. C:\Users\...\HealthPulse\config.py
# .parent        = the folder that contains it, i.e. the project root folder.
# Because of this, the project works on ANY computer, in ANY folder,
# without hardcoding a path like "C:\Users\megha\...".
PROJECT_ROOT = Path(__file__).resolve().parent

DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"                          # extracted raw CSV files
RAW_API_RESPONSES_DIR = RAW_DIR / "api_responses"   # original, untouched JSON
PROCESSED_DIR = DATA_DIR / "processed"              # cleaned and final datasets
EXTERNAL_DIR = DATA_DIR / "external"                # indicator and country metadata

OUTPUTS_DIR = PROJECT_ROOT / "outputs"
GRAPHS_DIR = OUTPUTS_DIR / "graphs"
EXCEL_DIR = OUTPUTS_DIR / "excel"
REPORTS_DIR = OUTPUTS_DIR / "reports"

LOGS_DIR = PROJECT_ROOT / "logs"
LOG_FILE = LOGS_DIR / "healthpulse.log"

ALL_DIRECTORIES = [
    RAW_DIR,
    RAW_API_RESPONSES_DIR,
    PROCESSED_DIR,
    EXTERNAL_DIR,
    GRAPHS_DIR,
    EXCEL_DIR,
    REPORTS_DIR,
    LOGS_DIR,
]

# ----------------------------------------------------------------------
# 2. WORLD BANK API SETTINGS
# ----------------------------------------------------------------------
API_BASE_URL = "https://api.worldbank.org/v2"
API_DOCUMENTATION_URL = (
    "https://datahelpdesk.worldbank.org/knowledgebase/articles/"
    "889386-developer-information-overview"
)

REQUEST_TIMEOUT_SECONDS = 30   # give up on a request if no reply after 30 seconds
MAX_RETRIES = 3                # try a failed request up to 3 times
RETRY_WAIT_SECONDS = 2         # wait 2 seconds before retrying (doubles each retry)
PAUSE_BETWEEN_REQUESTS_SECONDS = 0.5  # be polite: do not flood the server

# Records per page. 14 countries x 25 years = 350 records per indicator,
# so 100 per page means about 4 pages per indicator. This keeps each
# response small and means our pagination code is genuinely used.
PER_PAGE = 100

# ----------------------------------------------------------------------
# 3. YEARS TO COLLECT
# ----------------------------------------------------------------------
START_YEAR = 2000
END_YEAR = 2024

# ----------------------------------------------------------------------
# 4. COUNTRIES TO COLLECT
# ----------------------------------------------------------------------
# Keys are ISO3 country codes used by the World Bank API.
# Values are the country names exactly as the World Bank API returns them
# (checked against https://api.worldbank.org/v2/country?format=json).
# We use these later to detect inconsistent country names.
COUNTRIES = {
    # India and South Asian neighbours
    "IND": "India",
    "BGD": "Bangladesh",
    "PAK": "Pakistan",
    "LKA": "Sri Lanka",
    "NPL": "Nepal",
    # Other large emerging economies
    "CHN": "China",
    "IDN": "Indonesia",
    "BRA": "Brazil",
    "ZAF": "South Africa",
    "NGA": "Nigeria",
    # High-income comparison countries
    "USA": "United States",
    "GBR": "United Kingdom",
    "JPN": "Japan",
    # Global benchmark (an aggregate, NOT a country)
    "WLD": "World",
}

# Codes that are regional/global aggregates rather than individual countries.
# These are excluded from country rankings (highest/lowest) in the analysis.
AGGREGATE_CODES = {"WLD"}

# ----------------------------------------------------------------------
# 5. HEALTH INDICATORS TO COLLECT
# ----------------------------------------------------------------------
# Indicator codes, names and units were checked against the World Bank
# indicator metadata endpoint: https://api.worldbank.org/v2/indicator/<code>?format=json
#
# valid_min / valid_max are LOGICAL limits based on each indicator's
# definition (e.g. a percentage cannot be above 100). A value outside these
# limits is impossible and will FAIL validation. They are NOT used to
# delete unusual-but-possible values.
INDICATORS = {
    "SP.DYN.LE00.IN": {
        "short_name": "life_expectancy",
        "label": "Life expectancy at birth",
        "unit": "years",
        "valid_min": 0,
        "valid_max": 120,
    },
    "SP.DYN.IMRT.IN": {
        "short_name": "infant_mortality",
        "label": "Infant mortality rate",
        "unit": "deaths per 1,000 live births",
        "valid_min": 0,
        "valid_max": 1000,
    },
    "SH.DYN.MORT": {
        "short_name": "under5_mortality",
        "label": "Under-five mortality rate",
        "unit": "deaths per 1,000 live births",
        "valid_min": 0,
        "valid_max": 1000,
    },
    "SH.STA.MMRT": {
        "short_name": "maternal_mortality",
        "label": "Maternal mortality ratio (modeled estimate)",
        "unit": "deaths per 100,000 live births",
        "valid_min": 0,
        "valid_max": 100000,
    },
    "SH.XPD.CHEX.GD.ZS": {
        "short_name": "health_expenditure_gdp",
        "label": "Current health expenditure",
        "unit": "% of GDP",
        "valid_min": 0,
        "valid_max": 100,
    },
    "SH.IMM.MEAS": {
        "short_name": "measles_immunization",
        "label": "Measles immunization",
        "unit": "% of children ages 12-23 months",
        "valid_min": 0,
        "valid_max": 100,
    },
}

# ----------------------------------------------------------------------
# 6. SOURCE ATTRIBUTION (printed on every graph and in every report)
# ----------------------------------------------------------------------
SOURCE_NAME = "World Bank, World Development Indicators (WDI)"
SOURCE_ATTRIBUTION = "Source: World Bank, World Development Indicators (api.worldbank.org)"
DATA_LICENSE = "Creative Commons Attribution 4.0 (CC BY 4.0)"


def ensure_directories():
    """Create every project folder if it does not already exist."""
    for directory in ALL_DIRECTORIES:
        # parents=True  -> also create missing parent folders
        # exist_ok=True -> do not raise an error if the folder already exists
        directory.mkdir(parents=True, exist_ok=True)


def print_settings_summary():
    """Print the main settings so we can check them by eye."""
    number_of_years = END_YEAR - START_YEAR + 1
    expected_records = len(COUNTRIES) * number_of_years * len(INDICATORS)

    print("HealthPulse configuration")
    print("=" * 60)
    print(f"Project root : {PROJECT_ROOT}")
    print(f"API base URL : {API_BASE_URL}")
    print(f"Years        : {START_YEAR} to {END_YEAR} ({number_of_years} years)")
    print(f"Countries    : {len(COUNTRIES)} (including {len(AGGREGATE_CODES)} aggregate)")
    for code, name in COUNTRIES.items():
        marker = "  [aggregate]" if code in AGGREGATE_CODES else ""
        print(f"    {code}  {name}{marker}")
    print(f"Indicators   : {len(INDICATORS)}")
    for code, info in INDICATORS.items():
        print(f"    {code:<18} {info['label']} ({info['unit']})")
    print(f"Expected records (country x year x indicator): {expected_records}")
    print("=" * 60)


# This block only runs when you type "python config.py".
# It does NOT run when another file does "import config".
if __name__ == "__main__":
    ensure_directories()
    print_settings_summary()
    print("All project folders exist. Configuration OK.")