"""
main.py
=======
Runs the complete HealthPulse pipeline with one command, in the correct order:

    1. API collection      (src/api_collection.py)
    2. Data cleaning       (src/data_cleaning.py)
    3. Data validation     (src/validation.py)   <- the pipeline STOPS here if validation fails
    4. Analysis            (src/analysis.py)
    5. Graphs              (src/visualization.py)
    6. Excel dashboard     (src/excel_dashboard.py)
    7. Analytical report   (src/report_generator.py)

Run from the project root folder:
    python main.py                    # full run, downloads fresh data from the World Bank API
    python main.py --skip-collection  # reuse the raw data already collected (works offline)
"""

import argparse
import logging
import time

import config
from src.analysis import run_analysis
from src.api_collection import ApiError, run_collection
from src.data_cleaning import run_cleaning
from src.excel_dashboard import run_excel_dashboard
from src.logging_setup import setup_logging
from src.report_generator import run_report
from src.validation import run_validation
from src.visualization import run_visualization

logger = logging.getLogger("main")

RAW_CSV = config.RAW_DIR / "health_indicators_raw.csv"


def banner(number, total, title):
    print()
    print("#" * 70)
    print(f"#  STEP {number} of {total}: {title}")
    print("#" * 70)
    logger.info("Pipeline step %d of %d: %s", number, total, title)


def validate_step():
    overall, _ = run_validation()
    if overall != "PASS":
        raise RuntimeError("Validation FAILED. Analysis was not run. "
                           "See data/processed/validation_report.csv for the failing rules.")


def parse_arguments():
    parser = argparse.ArgumentParser(description="Run the HealthPulse data pipeline.")
    parser.add_argument("--skip-collection", action="store_true",
                        help="reuse data/raw/health_indicators_raw.csv instead of calling the API")
    return parser.parse_args()


def main():
    arguments = parse_arguments()
    setup_logging()
    start = time.perf_counter()

    steps = []
    if arguments.skip_collection:
        if not RAW_CSV.exists():
            raise SystemExit(f"{RAW_CSV} not found. Run 'python main.py' once without --skip-collection.")
        logger.info("Skipping API collection; using existing raw data: %s", RAW_CSV)
    else:
        steps.append(("API collection (World Bank)", run_collection))
    steps += [
        ("Data cleaning", run_cleaning),
        ("Data validation", validate_step),
        ("Statistical analysis", run_analysis),
        ("Graphs", run_visualization),
        ("Excel dashboard", run_excel_dashboard),
        ("Analytical report", run_report),
    ]

    for number, (title, function) in enumerate(steps, start=1):
        banner(number, len(steps), title)
        try:
            function()
        except (ApiError, RuntimeError, FileNotFoundError, PermissionError) as error:
            logger.error("Pipeline stopped at step %d (%s): %s", number, title, error)
            print(f"\nPIPELINE STOPPED at step {number} ({title}).")
            print(f"Reason: {error}")
            raise SystemExit(1)

    seconds = time.perf_counter() - start
    print()
    print("=" * 70)
    print(f"HEALTHPULSE PIPELINE COMPLETED: {len(steps)} steps in {seconds:.0f} seconds")
    print("=" * 70)
    print(f"Graphs : {config.GRAPHS_DIR.relative_to(config.PROJECT_ROOT)}")
    print(f"Excel  : {config.EXCEL_DIR.relative_to(config.PROJECT_ROOT)}")
    print(f"Report : {config.REPORTS_DIR.relative_to(config.PROJECT_ROOT)}")
    print(f"Log    : {config.LOG_FILE.relative_to(config.PROJECT_ROOT)}")
    logger.info("Pipeline completed in %.0f seconds", seconds)


if __name__ == "__main__":
    main()