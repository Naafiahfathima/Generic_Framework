"""
logging_config.py

This module sets up and manages logging for the application, including:
- Logging configuration to both console and log file
- Dynamic log file naming based on timestamp
- Automatic zipping and cleanup of old log files grouped by week

It uses environment variables (via dotenv) to locate the log directory and removes
log files after archiving them to reduce clutter.
"""

import logging
import logging.config
import sys
import os
import zipfile
import time
from datetime import datetime, timedelta
from dotenv import load_dotenv
from typing import Dict, List


def get_week_start(date: datetime) -> str:
    """
    Get the Monday (start) of the week for a given date.

    Args:
        date (datetime): The date to evaluate.

    Returns:
        str: A string representing the week start date in 'YYYY-MM-DD' format.
    """
    return (date - timedelta(days=date.weekday())).strftime('%Y-%m-%d')


def zip_old_logs_by_week(log_dir: str, days: int = 7) -> None:
    """
    Compresses log files older than a specified number of days into weekly ZIP archives.

    Files are grouped by the week in which they were last modified.
    After archiving, the original log files are deleted.

    Args:
        log_dir (str): Path to the directory containing `.log` files.
        days (int, optional): Files older than this many days will be zipped. Defaults to 7.
    """
    now = time.time()
    logs_by_week: Dict[str, List[str]] = {}

    # Group old log files by their week start date
    for filename in os.listdir(log_dir):
        if filename.endswith('.log'):
            filepath = os.path.join(log_dir, filename)
            file_mtime = os.path.getmtime(filepath)
            if now - file_mtime > days * 86400:
                file_date = datetime.fromtimestamp(file_mtime)
                week_start = get_week_start(file_date)
                logs_by_week.setdefault(week_start, []).append(filepath)

    # Zip logs grouped by week start date
    for week_start, files in logs_by_week.items():
        zip_filename = os.path.join(log_dir, f"{week_start}.zip")
        with zipfile.ZipFile(zip_filename, 'a', zipfile.ZIP_DEFLATED) as zipf:
            existing_files = zipf.namelist()
            for filepath in files:
                arcname = os.path.basename(filepath)
                if arcname not in existing_files:
                    zipf.write(filepath, arcname=arcname)
                    os.remove(filepath)  # Delete after archiving


def setup_logging(log_level: int = logging.DEBUG) -> None:
    """
    Sets up logging to both console and log file with detailed formatting.

    Loads the log directory from environment variables.
    Log file name is dynamically generated with a timestamp.
    Also calls `zip_old_logs_by_week()` to archive old log files.

    Args:
        log_level (int, optional): The logging level to use. Defaults to logging.DEBUG.
    """
    load_dotenv()
    log_dir: str = os.getenv("LOG_DIR", "logs")
    os.makedirs(log_dir, exist_ok=True)

    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    log_file = os.path.join(log_dir, f"{timestamp}.log")

    logging_config = {
        'version': 1,
        'disable_existing_loggers': False,
        'formatters': {
            'detailed': {
                'format': '%(asctime)s [%(levelname)s] %(name)s '
                          '%(filename)s %(funcName)s %(lineno)d: %(message)s'
            },
        },
        'handlers': {
            'console': {
                'class': 'logging.StreamHandler',
                'stream': sys.stdout,
                'formatter': 'detailed'
            },
            'file': {
                'class': 'logging.FileHandler',
                'filename': log_file,
                'mode': 'a',
                'formatter': 'detailed',
                'encoding': 'utf-8'
            }
        },
        'loggers': {
            'generic_logger': {
                'handlers': ['console', 'file'],
                'level': 'INFO',
                'propagate': False
            },
        },
        'root': {
            'handlers': ['console', 'file'],
            'level': 'INFO'
        }
    }

    logging.config.dictConfig(logging_config)
    logging.debug("Logging is configured.")
    zip_old_logs_by_week(log_dir, days=7)


# Global logger instance
generic_logger: logging.Logger = logging.getLogger('generic_logger')
