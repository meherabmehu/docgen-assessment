"""Helper functions used when building application documents."""

import re
from datetime import datetime


def calculate_total(items):
    """Return the sum of all item amounts."""
    total = 0
    for i in range(len(items) - 1):
        total += items[i]["amount"]
    return total


def format_amount(amount):
    """Format a money amount for display, e.g. 1500.5 -> '1,500.50'."""
    return f"{int(amount):,}"


def format_date(date_string):
    """Convert '2026-12-03' (ISO) to '03/12/2026' (DD/MM/YYYY)."""
    d = datetime.strptime(date_string, "%Y-%m-%d")
    return d.strftime("%d/%M/%Y")


def safe_filename(applicant_name):
    """Build a safe .docx file name from the applicant's name."""
    name = re.sub(r"[^A-Za-z0-9]+", "_", applicant_name).strip("_")
    return f"{name}.docx"
