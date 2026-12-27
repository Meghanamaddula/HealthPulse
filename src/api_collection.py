"""
api_collection.py
=================
Module 1: Collect public health data from the World Bank API.

What this script does, in order:
  1. Downloads metadata (official definitions) for each health indicator.
  2. Downloads metadata for each country (region, income group).
  3. For each indicator, downloads data for all countries and years,
     page by page (pagination), with timeouts, retries and error checks.
  4. Saves every API response EXACTLY as received (original JSON).
  5. Extracts the useful fields into one raw table (CSV), without
     changing any values.
  6. Saves a "collection manifest": a record of what was requested,
     when, and how many records were received.

Run from the project root folder (HealthPulse) with:
    python -m src.api_collection
"""

import json
import logging
import time
from datetime import datetime, timezone

import pandas as pd
import requests

import config
from src.logging_setup import setup_logging

logger = logging.getLogger(__name__)

# Status codes that usually mean "temporary problem, try again later":
# 429 = too many requests, 500/502/503/504 = server-side problems.
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class ApiError(Exception):
    """Raised when the API cannot give us valid data. Stops the collection."""


# ----------------------------------------------------------------------
# Low-level: one HTTP GET request with error handling
# ----------------------------------------------------------------------
def create_session():
    """
    Create a requests Session.

    A Session re-uses the same internet connection for many requests,
    which is faster and kinder to the server than reconnecting each time.
    The User-Agent header politely tells the server which program is asking.
    """
    session = requests.Session()
    session.headers.update({"User-Agent": "HealthPulse/1.0 (educational public-health data analysis)"})
    return session


def get_json(session, url, params):
    """
    Send one HTTP GET request and return (parsed_json, raw_text).

    - Retries on timeouts, connection failures and temporary server errors.
    - Raises ApiError for permanent errors (e.g. 400 Bad Request, 404 Not Found),
      for responses that are not valid JSON, and for World Bank error messages.
    """
    for attempt in range(1, config.MAX_RETRIES + 1):
        try:
            response = session.get(url, params=params, timeout=config.REQUEST_TIMEOUT_SECONDS)
        except requests.exceptions.Timeout:
            logger.warning("Timeout (attempt %d/%d): %s", attempt, config.MAX_RETRIES, url)
        except requests.exceptions.ConnectionError as error:
            logger.warning("Connection failed (attempt %d/%d): %s", attempt, config.MAX_RETRIES, error)
        else:
            # We got a reply from the server. Now check its status code.
            if response.status_code == 200:
                try:
                    parsed = response.json()
                except requests.exceptions.JSONDecodeError as error:
                    raise ApiError(f"Response is not valid JSON from {response.url}") from error

                # The World Bank API sometimes replies "200 OK" but the body
                # contains an error message instead of data, like:
                # [{"message": [{"id": "120", "key": "Invalid value", ...}]}]
                if isinstance(parsed, list) and parsed and isinstance(parsed[0], dict) and "message" in parsed[0]:
                    raise ApiError(f"World Bank API error for {response.url}: {parsed[0]['message']}")

                return parsed, response.text

            if response.status_code in RETRYABLE_STATUS_CODES:
                logger.warning(
                    "HTTP %d, temporary error (attempt %d/%d): %s",
                    response.status_code, attempt, config.MAX_RETRIES, response.url,
                )
            else:
                # 400, 401, 403, 404, ... -> retrying will not help.
                raise ApiError(f"HTTP {response.status_code} for {response.url}")

        # Wait before the next attempt: 2s, then 4s, then 8s ("exponential backoff").
        if attempt < config.MAX_RETRIES:
            wait_seconds = config.RETRY_WAIT_SECONDS * (2 ** (attempt - 1))
            logger.info("Waiting %d seconds before retrying...", wait_seconds)
            time.sleep(wait_seconds)

    raise ApiError(f"Request failed after {config.MAX_RETRIES} attempts: {url}")


def save_raw_response(raw_text, file_path):
    """Save an API response exactly as received, character for character."""
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(raw_text, encoding="utf-8")


# ----------------------------------------------------------------------
# Metadata: official indicator definitions and country information
# ----------------------------------------------------------------------
def collect_indicator_metadata(session, run_folder):
    """Download the official definition of each indicator and save it."""
    rows = []
    for indicator_code in config.INDICATORS:
        url = f"{config.API_BASE_URL}/indicator/{indicator_code}"
        parsed, raw_text = get_json(session, url, params={"format": "json"})
        save_raw_response(raw_text, run_folder / f"metadata_indicator_{indicator_code}.json")

        info = parsed[1][0]  # item 2 of the response = list with one indicator
        rows.append({
            "indicator_code": info["id"],
            "indicator_name": info["name"],
            "unit_used_in_project": config.INDICATORS[indicator_code]["unit"],
            "definition": info.get("sourceNote", ""),
            "source_organization": info.get("sourceOrganization", ""),
            "source_database": info.get("source", {}).get("value", ""),
        })
        logger.info("Metadata received: %s - %s", info["id"], info["name"])
        time.sleep(config.PAUSE_BETWEEN_REQUESTS_SECONDS)

    metadata_table = pd.DataFrame(rows)
    output_path = config.EXTERNAL_DIR / "indicator_metadata.csv"
    metadata_table.to_csv(output_path, index=False, encoding="utf-8")
    logger.info("Saved indicator metadata: %s", output_path)
    return metadata_table


def collect_country_metadata(session, run_folder):
    """Download region and income group for each country and save it."""
    country_codes = ";".join(config.COUNTRIES)  # "IND;BGD;PAK;..."
    url = f"{config.API_BASE_URL}/country/{country_codes}"
    parsed, raw_text = get_json(session, url, params={"format": "json", "per_page": 100})
    save_raw_response(raw_text, run_folder / "metadata_countries.json")

    rows = []
    for country in parsed[1]:
        rows.append({
            "country_iso3": country["id"],
            "country_iso2": country["iso2Code"],
            "country_name": country["name"],
            "region": country["region"]["value"],
            "income_level": country["incomeLevel"]["value"],
        })

    country_table = pd.DataFrame(rows)
    output_path = config.EXTERNAL_DIR / "country_metadata.csv"
    country_table.to_csv(output_path, index=False, encoding="utf-8")
    logger.info("Saved country metadata for %d countries: %s", len(country_table), output_path)
    return country_table


# ----------------------------------------------------------------------
# Main data collection: one indicator, all pages
# ----------------------------------------------------------------------
def collect_indicator_data(session, indicator_code, run_folder):
    """
    Download all pages of data for ONE indicator.

    Returns (list_of_records, summary_dict). Each record is one
    country-year observation exactly as the API sent it, plus the name of
    the JSON file it came from (for traceability).
    """
    country_codes = ";".join(config.COUNTRIES)
    url = f"{config.API_BASE_URL}/country/{country_codes}/indicator/{indicator_code}"

    all_records = []
    page_number = 1
    total_pages = 1          # updated after the first page arrives
    reported_total = None

    # Pagination loop: keep asking for the next page until we have them all.
    while page_number <= total_pages:
        params = {
            "format": "json",
            "date": f"{config.START_YEAR}:{config.END_YEAR}",
            "per_page": config.PER_PAGE,
            "page": page_number,
        }
        parsed, raw_text = get_json(session, url, params)

        file_name = f"{indicator_code}_page_{page_number:02d}.json"
        save_raw_response(raw_text, run_folder / file_name)

        # A normal response is a list of 2 items: [page_info, records]
        if not isinstance(parsed, list) or len(parsed) != 2:
            raise ApiError(f"Unexpected response structure for {indicator_code}, page {page_number}")

        page_info, records = parsed
        total_pages = int(page_info["pages"])
        reported_total = int(page_info["total"])
        records = records or []  # an empty result arrives as null -> use empty list

        for record in records:
            record["_source_file"] = file_name
        all_records.extend(records)

        logger.info(
            "%s: page %d of %d received (%d records)",
            indicator_code, page_number, total_pages, len(records),
        )
        page_number += 1
        time.sleep(config.PAUSE_BETWEEN_REQUESTS_SECONDS)

    # Completeness check: did we receive every record the API said exists?
    if len(all_records) != reported_total:
        raise ApiError(
            f"{indicator_code}: API reported {reported_total} records "
            f"but {len(all_records)} were received"
        )

    summary = {
        "indicator_code": indicator_code,
        "pages": total_pages,
        "records_reported_by_api": reported_total,
        "records_received": len(all_records),
        "records_with_value": sum(1 for r in all_records if r.get("value") is not None),
    }
    return all_records, summary


def extract_fields(records, retrieved_at_utc):
    """
    Turn nested JSON records into flat table rows.

    IMPORTANT: no values are changed here. The year stays as text, and a
    missing value (JSON null) stays missing. Cleaning happens later in
    data_cleaning.py, so that the raw table matches the JSON exactly.
    """
    rows = []
    for record in records:
        rows.append({
            "country_iso3": record.get("countryiso3code"),
            "country_iso2": record.get("country", {}).get("id"),
            "country_name": record.get("country", {}).get("value"),
            "indicator_code": record.get("indicator", {}).get("id"),
            "indicator_name": record.get("indicator", {}).get("value"),
            "year": record.get("date"),
            "value": record.get("value"),
            "unit": record.get("unit"),
            "obs_status": record.get("obs_status"),
            "decimal": record.get("decimal"),
            "source_file": record.get("_source_file"),
            "retrieved_at_utc": retrieved_at_utc,
        })
    return rows


# ----------------------------------------------------------------------
# Orchestration
# ----------------------------------------------------------------------
def run_collection():
    """Run the full collection and return the raw table (pandas DataFrame)."""
    config.ensure_directories()

    started_at = datetime.now(timezone.utc)
    retrieved_at_utc = started_at.strftime("%Y-%m-%dT%H:%M:%SZ")

    # Each run gets its own folder, so earlier original responses are never overwritten.
    run_id = started_at.strftime("run_%Y%m%dT%H%M%SZ")
    run_folder = config.RAW_API_RESPONSES_DIR / run_id
    run_folder.mkdir(parents=True, exist_ok=False)

    logger.info("=" * 60)
    logger.info("HealthPulse API collection started: %s", run_id)
    logger.info("Original JSON responses will be saved in: %s", run_folder)

    session = create_session()
    collect_indicator_metadata(session, run_folder)
    collect_country_metadata(session, run_folder)

    all_rows = []
    summaries = []
    for indicator_code in config.INDICATORS:
        records, summary = collect_indicator_data(session, indicator_code, run_folder)
        all_rows.extend(extract_fields(records, retrieved_at_utc))
        summaries.append(summary)
        logger.info(
            "%s complete: %d records, %d with a value, %d missing",
            indicator_code, summary["records_received"], summary["records_with_value"],
            summary["records_received"] - summary["records_with_value"],
        )

    raw_table = pd.DataFrame(all_rows)
    if raw_table.empty:
        raise ApiError("No records were collected.")

    raw_csv_path = config.RAW_DIR / "health_indicators_raw.csv"
    raw_table.to_csv(raw_csv_path, index=False, encoding="utf-8")
    logger.info("Saved raw dataset (%d rows): %s", len(raw_table), raw_csv_path)

    # The manifest documents exactly what was collected, for reproducibility.
    manifest = {
        "run_id": run_id,
        "retrieved_at_utc": retrieved_at_utc,
        "source": config.SOURCE_NAME,
        "api_base_url": config.API_BASE_URL,
        "api_documentation": config.API_DOCUMENTATION_URL,
        "data_license": config.DATA_LICENSE,
        "countries_requested": config.COUNTRIES,
        "years_requested": f"{config.START_YEAR}:{config.END_YEAR}",
        "per_page": config.PER_PAGE,
        "indicators": summaries,
        "total_records": len(raw_table),
        "total_records_with_value": int(raw_table["value"].notna().sum()),
        "original_json_folder": str(run_folder.relative_to(config.PROJECT_ROOT)),
        "raw_csv": str(raw_csv_path.relative_to(config.PROJECT_ROOT)),
    }
    manifest_path = config.RAW_DIR / "collection_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    logger.info("Saved collection manifest: %s", manifest_path)

    print_summary(summaries, raw_table, run_folder)
    return raw_table


def print_summary(summaries, raw_table, run_folder):
    """Print a short, readable summary table in the terminal."""
    print()
    print("COLLECTION SUMMARY")
    print("=" * 72)
    print(f"{'Indicator':<20}{'Pages':>6}{'Records':>10}{'With value':>12}{'Missing':>10}")
    print("-" * 72)
    for s in summaries:
        missing = s["records_received"] - s["records_with_value"]
        print(f"{s['indicator_code']:<20}{s['pages']:>6}{s['records_received']:>10}"
              f"{s['records_with_value']:>12}{missing:>10}")
    print("-" * 72)
    total_with_value = int(raw_table["value"].notna().sum())
    print(f"{'TOTAL':<20}{'':>6}{len(raw_table):>10}{total_with_value:>12}"
          f"{len(raw_table) - total_with_value:>10}")
    print("=" * 72)
    json_files = len(list(run_folder.glob("*.json")))
    print(f"Original JSON files saved: {json_files} (in {run_folder.relative_to(config.PROJECT_ROOT)})")
    print("Collection finished successfully.")


if __name__ == "__main__":
    setup_logging()
    try:
        run_collection()
    except ApiError as error:
        logger.error("Collection stopped: %s", error)
        raise SystemExit(1)