"""Command line: `sample` makes fake reports, `run` audits a pair of reports."""

import argparse
import json
from collections import defaultdict
from datetime import date

from .audit import audit
from .files import read_charges, read_events, write_findings
from .sample import make_sample


def main(argv=None):
    parser = argparse.ArgumentParser(prog="billing_audit", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    sample = commands.add_parser("sample", help="make fake reports with known errors")
    sample.add_argument("--out", default="sample_data")
    sample.add_argument("--clients", type=int, default=40)
    sample.add_argument("--seed", type=int, default=7)

    run = commands.add_parser("run", help="audit an events report against a charges report")
    run.add_argument("--events", default="sample_data/events.csv")
    run.add_argument("--charges", default="sample_data/charges.csv")
    run.add_argument("--rules", default="rules.json")
    run.add_argument("--as-of", type=date.fromisoformat, required=True, help="date the reports were pulled")
    run.add_argument("--out", default="findings.csv")

    args = parser.parse_args(argv)
    if args.command == "sample":
        make_sample(args.out, args.clients, args.seed)
        print(f"Wrote fake reports to {args.out}/")
        return 0

    with open(args.rules, encoding="utf-8") as file:
        rules = json.load(file)
    events, event_problems = read_events(args.events)
    charges, charge_problems = read_charges(args.charges)
    findings = audit(events, charges, rules, args.as_of)
    write_findings(args.out, findings)
    print_summary(events, charges, findings, event_problems + charge_problems)
    print(f"\nDetails: {args.out}")
    return 0


def print_summary(events, charges, findings, problems):
    print(f"Checked {len(events)} events against {len(charges)} charges.\n")
    totals = defaultdict(lambda: [0, 0])
    for finding in findings:
        totals[finding.kind][0] += 1
        totals[finding.kind][1] += finding.amount
    for kind, (count, amount) in sorted(totals.items()):
        print(f"  {kind:<20}{count:>5}   ${amount:>10,.2f} billed")
    if not findings:
        print("  No findings.")
    if problems:
        print(f"\nCould not read {len(problems)} row(s):")
        for problem in problems:
            print(f"  {problem}")
