"""
logging_setup.py
================
One shared function that switches on logging for the whole project.

Logging = the program writes a diary of what it did, with a timestamp,
both to the terminal and to the file logs/healthpulse.log.
Every module in src/ calls setup_logging() once when it starts.
"""

import logging

import config


def setup_logging(level=logging.INFO):
    """Send log messages to the terminal AND to logs/healthpulse.log."""
    config.LOGS_DIR.mkdir(parents=True, exist_ok=True)

    root_logger = logging.getLogger()

    # If logging was already set up (e.g. main.py set it up before calling
    # this module), do nothing. Otherwise every message would print twice.
    if root_logger.handlers:
        return

    root_logger.setLevel(level)

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # mode="a" = append: new runs are added to the end of the log file,
    # so the history of earlier runs is kept.
    file_handler = logging.FileHandler(config.LOG_FILE, mode="a", encoding="utf-8")
    file_handler.setFormatter(formatter)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)

    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)