from datetime import datetime, timezone

import pytest

from backend.imports import parse_csv


HEADER = "id,timestamp,sender,receiver,amount,channel\n"


def test_valid_payments_survive_bad_rows_and_duplicate_ids():
    content = (
        HEADER
        + "T1,2026-01-01T09:30:00+05:30,A,B, 199.50 ,UPI\n"
        + "T2,2026-01-01T04:30:00Z,A,C, ,UPI\n"
        + "T1,2026-01-01T04:40:00Z,A,B,42,UPI\n"
        + "T2,2026-01-01 05:00:00,B,A,70,NEFT\n"
    )
    rows, errors = parse_csv(content.encode("utf-8-sig"))
    assert [row["id"] for row in rows] == ["T1", "T2"]
    assert rows[0]["amount"] == 199.50
    assert rows[0]["timestamp"] == datetime(2026, 1, 1, 4, 0, tzinfo=timezone.utc)
    assert rows[1]["timestamp"] == datetime(2026, 1, 1, 5, 0, tzinfo=timezone.utc)
    assert [error["row"] for error in errors] == [3, 4]
    assert "amount" in errors[0]["reason"]
    assert "Duplicate" in errors[1]["reason"]


@pytest.mark.parametrize("amount", ["0", "-5", "NaN", "inf", "free", "1.005", "1,000", "1000000000000"])
def test_invalid_amounts_are_skipped(amount):
    rows, errors = parse_csv((HEADER + f"T1,2026-01-01T00:00:00Z,A,B,{amount},UPI").encode())
    assert rows == []
    assert errors[0]["row"] == 2


def test_bad_accounts_and_timestamps_have_row_numbers():
    content = (
        HEADER
        + "T1,2026-01-01T09:00:00Z,A,A,5,UPI\n"
        + "T2,2026-02-30T09:00:00Z,A,B,5,UPI\n"
        + "T3,2026-01-01T09:00:00Z,,B,5,UPI\n"
    )
    rows, errors = parse_csv(content.encode())
    assert not rows
    assert [error["row"] for error in errors] == [2, 3, 4]


@pytest.mark.parametrize("content", [b"\xff", b"id,amount\n", HEADER.encode(), HEADER.encode() + b'"T1'])
def test_unusable_files_are_rejected(content):
    with pytest.raises(ValueError):
        parse_csv(content)
