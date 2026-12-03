"""Helper functions used when building application documents."""

import re
import unicodedata
from datetime import datetime
from decimal import Decimal
from uuid import uuid4


def calculate_total(items):
    """Add amounts in decimal arithmetic and preserve the numeric return interface."""
    total = sum((Decimal(str(item["amount"])) for item in items), Decimal(0))
    return float(total)


def format_amount(amount):
    """Format a money amount for display, e.g. 1500.5 -> '1,500.50'."""
    return f"{Decimal(str(amount)):,.2f}"


def format_date(date_string):
    """Convert '2026-12-03' (ISO) to '03/12/2026' (DD/MM/YYYY)."""
    d = datetime.strptime(date_string, "%Y-%m-%d")
    return d.strftime("%d/%m/%Y")


def safe_filename(applicant_name):
    """Use a bounded Unicode name and a fresh identifier for every document."""
    name = unicodedata.normalize("NFC", applicant_name)
    slug = "".join(ch if unicodedata.category(ch)[0] in "LMN" else "_" for ch in name)
    slug = re.sub(r"_+", "_", slug).strip("_")[:48].rstrip("_")
    return f"application_{slug or 'applicant'}_{uuid4().hex}.docx"
