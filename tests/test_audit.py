import csv
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from billing_audit.audit import (
    CODE_NOT_ALLOWED,
    DUPLICATE_CHARGE,
    MISSING_FOLLOW_UP,
    UNKNOWN_EVENT_TYPE,
    Charge,
    Event,
    audit,
)
from billing_audit.cli import main
from billing_audit.files import read_charges, read_events
from billing_audit.sample import END, make_sample

RULES = json.loads((Path(__file__).parent.parent / "rules.json").read_text())
AS_OF = date(2026, 3, 31)


def day(number):
    return date(2026, 3, number)


def stay(start=1, end=10, event_type="Hospital stay"):
    return Event("C-1", event_type, day(start), day(end) if end else None)


def charge(number, code, charge_id="CH-1", client="C-1"):
    return Charge(charge_id, client, day(number), code, Decimal("100"))


def kinds(events, charges, as_of=AS_OF):
    return [finding.kind for finding in audit(events, charges, RULES, as_of)]


FOLLOW_UP = charge(11, "FOLLOW-UP", "CH-F")


def test_allowed_code_is_clean():
    assert kinds([stay()], [charge(5, "BED-HOLD"), FOLLOW_UP]) == []


def test_wrong_code_while_away_is_flagged():
    assert kinds([stay()], [charge(5, "DAILY-CARE"), FOLLOW_UP]) == [CODE_NOT_ALLOWED]


@pytest.mark.parametrize("edge_day", [1, 10])
def test_days_they_leave_and_return_can_be_billed_normally(edge_day):
    assert kinds([stay()], [charge(edge_day, "DAILY-CARE"), FOLLOW_UP]) == []


def test_open_event_still_checks_codes_but_not_follow_up():
    assert kinds([stay(end=None)], [charge(20, "DAILY-CARE")]) == [CODE_NOT_ALLOWED]


def test_another_clients_charge_is_ignored():
    assert kinds([stay()], [charge(5, "DAILY-CARE", client="C-2"), FOLLOW_UP]) == []


def test_overlapping_events_flag_a_charge_once():
    events = [stay(1, 10), stay(3, 9)]
    assert kinds(events, [charge(5, "DAILY-CARE"), FOLLOW_UP]) == [CODE_NOT_ALLOWED]


@pytest.mark.parametrize("visit_day, expected", [(10, []), (13, []), (14, [MISSING_FOLLOW_UP])])
def test_follow_up_window(visit_day, expected):
    assert kinds([stay()], [charge(visit_day, "FOLLOW-UP")]) == expected


def test_follow_up_is_not_late_until_the_deadline_passes():
    assert kinds([stay()], [], as_of=day(13)) == []
    assert kinds([stay()], [], as_of=day(14)) == [MISSING_FOLLOW_UP]


def test_unknown_event_type_is_reported():
    assert kinds([stay(event_type="Mystery")], []) == [UNKNOWN_EVENT_TYPE]


def test_second_identical_charge_is_a_duplicate():
    charges = [charge(20, "DAILY-CARE", "CH-1"), charge(20, "DAILY-CARE", "CH-2")]
    findings = audit([], charges, RULES, AS_OF)
    assert [(f.kind, f.charge_id) for f in findings] == [(DUPLICATE_CHARGE, "CH-2")]


def test_bad_rows_are_reported_with_line_numbers(tmp_path):
    path = tmp_path / "charges.csv"
    path.write_text(
        "charge_id,client_id,service_date,code,amount\n"
        "CH-1,C-1,2026-03-01,DAILY-CARE,100\n"
        "CH-2,C-1,03/02/2026,DAILY-CARE,100\n"
        "CH-3,,2026-03-03,DAILY-CARE,100\n"
        "CH-4,C-1,2026-03-04,DAILY-CARE,abc\n"
    )
    charges, problems = read_charges(path)
    assert len(charges) == 1
    assert ["line 3" in problems[0], "line 4" in problems[1], "line 5" in problems[2]] == [True] * 3


@pytest.mark.parametrize("seed", range(25))
def test_finds_exactly_the_planted_errors(tmp_path, seed):
    """No misses and no false alarms, across 25 different fake data sets."""
    make_sample(tmp_path, clients=30, seed=seed)
    events, event_problems = read_events(tmp_path / "events.csv")
    charges, charge_problems = read_charges(tmp_path / "charges.csv")
    assert event_problems + charge_problems == []

    found = sorted((f.kind, f.client_id, str(f.on)) for f in audit(events, charges, RULES, END))
    with open(tmp_path / "answer_key.csv", newline="") as file:
        planted = sorted((r["kind"], r["client_id"], r["date"]) for r in csv.DictReader(file))
    assert planted
    assert found == planted


def test_command_line_end_to_end(tmp_path, capsys):
    data, out = tmp_path / "data", tmp_path / "findings.csv"
    assert main(["sample", "--out", str(data)]) == 0
    rules = str(Path(__file__).parent.parent / "rules.json")
    args = ["run", "--events", str(data / "events.csv"), "--charges", str(data / "charges.csv")]
    assert main([*args, "--rules", rules, "--as-of", str(END), "--out", str(out)]) == 0
    assert "CODE_NOT_ALLOWED" in capsys.readouterr().out
    assert len(out.read_text().splitlines()) > 1
