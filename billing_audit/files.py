"""Read the two reports and write the findings."""

import csv
from datetime import date
from decimal import Decimal, InvalidOperation

from .audit import Charge, Event


def read_events(path):
    def parse(row):
        start = date.fromisoformat(row["start_date"])
        end = date.fromisoformat(row["end_date"]) if row["end_date"] else None
        if end and end < start:
            raise ValueError("end_date is before start_date")
        return Event(required(row, "client_id"), row["event_type"], start, end)

    return read_rows(path, parse)


def read_charges(path):
    def parse(row):
        try:
            amount = Decimal(row["amount"])
        except InvalidOperation:
            raise ValueError(f"bad amount '{row['amount']}'") from None
        return Charge(
            required(row, "charge_id"),
            required(row, "client_id"),
            date.fromisoformat(row["service_date"]),
            row["code"],
            amount,
        )

    return read_rows(path, parse)


def required(row, column):
    if not row[column]:
        raise ValueError(f"{column} is blank")
    return row[column]


def read_rows(path, parse):
    """Return (good rows, problems). Bad rows are reported, never dropped quietly."""
    good, problems = [], []
    with open(path, newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        for row in reader:
            row = {key: (value or "").strip() for key, value in row.items() if key}
            try:
                good.append(parse(row))
            except ValueError as error:
                problems.append(f"{path} line {reader.line_num}: {error}")
    return good, problems


def write_findings(path, findings):
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["kind", "client_id", "date", "charge_id", "amount", "detail"])
        for f in findings:
            writer.writerow([f.kind, f.client_id, f.on, f.charge_id, f.amount, f.detail])
