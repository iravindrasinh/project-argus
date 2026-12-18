"""Validate an uploaded payment ledger before any records are saved."""

import csv
import io
import re
from datetime import datetime, timezone
from decimal import Decimal


COLUMNS = ("id", "timestamp", "sender", "receiver", "amount", "channel")
MAX_ROWS = 5_000


def parse_time(text):
    """Accept ISO timestamps. A missing offset means UTC for this dataset."""
    if not re.match(r"^\d{4}-\d\d-\d\d[T ]\d\d:\d\d", text):
        raise ValueError("Use a date and time such as 2026-01-15T09:30:00Z.")
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        timestamp = datetime.fromisoformat(text)
        if timestamp.tzinfo is None:
            return timestamp.replace(tzinfo=timezone.utc)
        return timestamp.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        raise ValueError("Invalid date, time or UTC offset.") from None


def parse_amount(text):
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", text):
        raise ValueError("Enter a positive INR amount with up to two decimal places.")
    amount = Decimal(text)
    if amount <= 0 or amount >= 1_000_000_000_000:
        raise ValueError("Amount must be between 0.01 and 999999999999.99 INR.")
    return float(amount)


def parse_row(row):
    for column in COLUMNS:
        if not row[column]:
            raise ValueError(f"Missing {column}.")
    for column in ("id", "sender", "receiver"):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.@-]{0,63}", row[column]):
            raise ValueError(f"Invalid {column}. Use a short account or transaction ID.")
    if row["sender"] == row["receiver"]:
        raise ValueError("Sender and receiver must be different accounts.")
    if len(row["channel"]) > 40 or not row["channel"].isprintable():
        raise ValueError("Channel must be up to 40 printable characters.")
    row["timestamp"] = parse_time(row["timestamp"])
    row["amount"] = parse_amount(row["amount"])
    return row


def parse_csv(content: bytes) -> tuple[list[dict], list[dict]]:
    """Return valid rows and row errors. Reject unusable files as a whole."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("Save the CSV as UTF-8 and try again.") from None

    rows = []
    errors = []
    seen_ids = set()
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    try:
        header = [name.strip() for name in next(reader, [])]
        if len(header) != len(COLUMNS) or set(header) != set(COLUMNS):
            raise ValueError("Expected CSV columns " + ", ".join(COLUMNS) + ".")

        for fields in reader:
            if not fields:
                continue
            if len(rows) + len(errors) >= MAX_ROWS:
                raise ValueError(f"Import at most {MAX_ROWS:,} payments per file.")
            try:
                if len(fields) != len(header):
                    raise ValueError("Expected six fields. Check for missing or extra commas.")
                row = dict(zip(header, (value.strip() for value in fields)))
                payment = parse_row(row)
                if payment["id"] in seen_ids:
                    raise ValueError("Duplicate transaction ID in this file.")
                seen_ids.add(payment["id"])
                rows.append(payment)
            except ValueError as exc:
                errors.append({"row": reader.line_num, "reason": str(exc)})
    except csv.Error:
        raise ValueError(f"Malformed CSV near line {reader.line_num}.") from None

    if not rows and not errors:
        raise ValueError("Add at least one payment below the header.")
    return rows, errors
