# Billing audit

Finds billing errors by comparing two reports: when clients were away, and what was billed for them.

If a client is in the hospital, billing a normal day of care is an error that can lead to a denied or clawed-back claim. The two facts usually sit in different reports, so nobody sees the conflict. This tool checks every charge against every event.

> Everything here is made up: clients, codes, prices, and billing rules. There is no real patient or employer data.

## Try it

Needs Python 3.10 or later. Nothing to install.

```bash
python -m billing_audit sample                     # make fake reports with known errors
python -m billing_audit run --as-of 2026-06-30     # audit them
```

```
Checked 151 events against 7182 charges.

  CODE_NOT_ALLOWED       40   $  7,200.00 billed
  DUPLICATE_CHARGE       26   $  4,680.00 billed
  MISSING_FOLLOW_UP      17   $      0.00 billed
  UNKNOWN_EVENT_TYPE      5   $      0.00 billed
```

`findings.csv` lists each one with the client, date, charge, and reason.

## What it checks

| Finding | Meaning |
|---|---|
| `CODE_NOT_ALLOWED` | The code can't be billed while the client is on that kind of leave. |
| `DUPLICATE_CHARGE` | The same client, day, and code was billed twice. |
| `MISSING_FOLLOW_UP` | The client came back, and the follow-up visit wasn't billed in time. |
| `UNKNOWN_EVENT_TYPE` | No rule covers this event, so a person needs to look at it. |

The rules live in [`rules.json`](rules.json), so changing a billing rule doesn't mean changing code.

## Design choices

- **Only the days in between are checked.** On the day someone leaves or returns, normal care can be billed.
- **A follow-up isn't missing until it's late.** `--as-of` is the date the reports were pulled. Without it, last week's returns would show up as errors.
- **Bad rows are reported, not dropped.** A row with an unreadable date is listed with its line number. Skipping it quietly would make the audit look cleaner than it is.
- **A person decides.** The tool lists findings and never changes a charge.

## How it's tested

The sample generator plants errors and saves an answer key. The tests build 25 different data sets and require the audit to find exactly the planted errors, with no misses and no false alarms. Other tests cover the edges: leave and return days, overlapping events, clients who are still away, and deadlines.

```bash
pip install pytest
python -m pytest
```

## Limits

- It checks for charges that shouldn't exist, not for care that was given and never billed.
- The dollar figures show what was billed on flagged charges, not what a payer would take back.
- Real rules vary by payer and contract. These are simple on purpose.

## Background

I first wrote a script like this while working at a behavioral health provider. This version is a rebuild with invented data and rules.
