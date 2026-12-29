"""The billing checks. No file access here, so every rule is easy to test."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

CODE_NOT_ALLOWED = "CODE_NOT_ALLOWED"
DUPLICATE_CHARGE = "DUPLICATE_CHARGE"
MISSING_FOLLOW_UP = "MISSING_FOLLOW_UP"
UNKNOWN_EVENT_TYPE = "UNKNOWN_EVENT_TYPE"


@dataclass(frozen=True)
class Event:
    """A period when a client was away. `end` is None while they are still away."""

    client_id: str
    event_type: str
    start: date
    end: date | None


@dataclass(frozen=True)
class Charge:
    charge_id: str
    client_id: str
    service_date: date
    code: str
    amount: Decimal


@dataclass(frozen=True)
class Finding:
    kind: str
    client_id: str
    on: date
    detail: str
    charge_id: str = ""
    amount: Decimal = Decimal("0")


def audit(events, charges, rules, as_of):
    """Return every finding, sorted by client and date.

    `as_of` is the date the reports were pulled. Without it, a follow-up that
    isn't due yet would look like one that was missed.
    """
    charges_by_client = defaultdict(list)
    for charge in charges:
        charges_by_client[charge.client_id].append(charge)

    findings = find_duplicates(charges)
    already_flagged = set()  # Overlapping events must not flag one charge twice.

    for event in events:
        rule = rules["event_types"].get(event.event_type)
        if rule is None:
            findings.append(
                Finding(
                    UNKNOWN_EVENT_TYPE,
                    event.client_id,
                    event.start,
                    f"No rule for event type '{event.event_type}'",
                )
            )
            continue

        client_charges = charges_by_client[event.client_id]
        for finding in find_bad_codes(event, client_charges, rule):
            if finding.charge_id not in already_flagged:
                already_flagged.add(finding.charge_id)
                findings.append(finding)

        if rule["needs_follow_up"]:
            findings.extend(find_missing_follow_up(event, client_charges, rules, as_of))

    return sorted(findings, key=lambda f: (f.client_id, f.on, f.kind, f.charge_id))


def find_bad_codes(event, charges, rule):
    """Flag codes that can't be billed while the client is away.

    The days they leave and return are skipped, because normal service can
    happen on either one.
    """
    for charge in charges:
        after_start = charge.service_date > event.start
        before_end = event.end is None or charge.service_date < event.end
        if after_start and before_end and charge.code not in rule["allowed_codes"]:
            allowed = ", ".join(rule["allowed_codes"])
            yield Finding(
                CODE_NOT_ALLOWED,
                charge.client_id,
                charge.service_date,
                f"{charge.code} billed during '{event.event_type}'; allowed: {allowed}",
                charge.charge_id,
                charge.amount,
            )


def find_missing_follow_up(event, charges, rules, as_of):
    """Flag a return with no follow-up visit, once the deadline has passed."""
    if event.end is None:
        return
    deadline = event.end + timedelta(days=rules["follow_up_days"])
    if as_of <= deadline:
        return
    for charge in charges:
        if charge.code == rules["follow_up_code"] and event.end <= charge.service_date <= deadline:
            return
    yield Finding(
        MISSING_FOLLOW_UP,
        event.client_id,
        event.end,
        f"No follow-up by {deadline} after '{event.event_type}'",
    )


def find_duplicates(charges):
    """Flag the second and later charge for the same client, day, and code."""
    seen = {}
    findings = []
    for charge in charges:
        key = (charge.client_id, charge.service_date, charge.code)
        if key in seen:
            findings.append(
                Finding(
                    DUPLICATE_CHARGE,
                    charge.client_id,
                    charge.service_date,
                    f"{charge.code} already billed as {seen[key]}",
                    charge.charge_id,
                    charge.amount,
                )
            )
        else:
            seen[key] = charge.charge_id
    return findings
