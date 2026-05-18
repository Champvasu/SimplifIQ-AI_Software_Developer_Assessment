"""
backend/error_handler.py – Centralised pipeline error logging helper.

Public API
----------
pipeline_error(step: str, exc: Exception, lead_email: str) -> None
    Logs the error with step context and optionally persists to a local
    error log file for post-mortem debugging.
"""

import logging
import os
import traceback
from datetime import datetime
from pathlib import Path

logger = logging.getLogger("simplifiq.error_handler")

# Local error log directory
LOG_DIR = Path(__file__).parent.parent / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
ERROR_LOG_FILE = LOG_DIR / "pipeline_errors.log"


def pipeline_error(step: str, exc: Exception, lead_email: str = "unknown") -> None:
    """
    Log a pipeline step error both via the standard logger and to a local file.

    Parameters
    ----------
    step       : str        Name of the pipeline step that failed (e.g. "enrichment").
    exc        : Exception  The caught exception.
    lead_email : str        The lead's email for traceability.
    """
    tb = traceback.format_exc()
    message = (
        f"[PIPELINE ERROR] step={step!r} | lead={lead_email!r} | "
        f"error={type(exc).__name__}: {exc}"
    )

    logger.error(message)
    logger.debug(tb)

    # Persist to local file for debugging / auditing
    try:
        timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
        with open(ERROR_LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"\n{'='*70}\n")
            f.write(f"Timestamp : {timestamp}\n")
            f.write(f"Step      : {step}\n")
            f.write(f"Lead      : {lead_email}\n")
            f.write(f"Error     : {type(exc).__name__}: {exc}\n")
            f.write(f"Traceback :\n{tb}\n")
    except OSError as write_exc:
        logger.warning(f"Could not write to error log file: {write_exc}")
