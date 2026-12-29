"""Make fake reports with known errors, plus an answer key to check against."""

import csv
import random
from datetime import date, timedelta
from pathlib import Path

from .audit import CODE_NOT_ALLOWED, DUPLICATE_CHARGE, MISSING_FOLLOW_UP, UNKNOWN_EVENT_TYPE

START = date(2026, 1, 1)
END = date(2026, 6, 30)
PRICES = {"DAILY-CARE": 180, "BED-HOLD": 95, "CASE-MGMT": 60, "FOLLOW-UP": 75}
AWAY_CODE = {"Hospital stay": "BED-HOLD", "Rehab stay": "CASE-MGMT", "Family visit": "BED-HOLD"}


def make_sample(folder, clients=40, seed=7, error_rate=0.12):
    rng = random.Random(seed)
    events, charges, answers = [], [], []

    def add_charge(client, day, code):
        charges.append([f"CH-{len(charges) + 1:05d}", client, day, code, f"{PRICES[code]}.00"])

    for number in range(1, clients + 1):
        client = f"C-{1000 + number}"
        day = START
        while day <= END:
            # Time at home, billed as daily care.
            leave_on = day + timedelta(days=rng.randint(15, 60))
            while day < min(leave_on, END + timedelta(days=1)):
                add_charge(client, day, "DAILY-CARE")
                if rng.random() < error_rate / 30:
                    add_charge(client, day, "DAILY-CARE")
                    answers.append([DUPLICATE_CHARGE, client, day])
                day += timedelta(days=1)
            if leave_on > END:
                break

            # Time away.
            event_type = rng.choice(list(AWAY_CODE))
            back_on = leave_on + timedelta(days=rng.randint(2, 10))
            still_away = back_on > END
            unknown = rng.random() < error_rate / 3
            events.append(
                [client, "Away (other)" if unknown else event_type, leave_on, "" if still_away else back_on]
            )
            if unknown:
                answers.append([UNKNOWN_EVENT_TYPE, client, leave_on])

            day = leave_on + timedelta(days=1)
            while day < min(back_on, END + timedelta(days=1)):
                wrong = not unknown and rng.random() < error_rate / 2
                add_charge(client, day, "DAILY-CARE" if wrong else AWAY_CODE[event_type])
                if wrong:
                    answers.append([CODE_NOT_ALLOWED, client, day])
                day += timedelta(days=1)

            # The return, with a follow-up visit when the rules call for one.
            if still_away:
                break
            day = back_on
            if not unknown and event_type != "Family visit":
                visit_on = back_on + timedelta(days=rng.randint(0, 3))
                deadline_passed = back_on + timedelta(days=3) < END
                if deadline_passed and rng.random() < error_rate:
                    answers.append([MISSING_FOLLOW_UP, client, back_on])
                elif visit_on <= END:
                    add_charge(client, visit_on, "FOLLOW-UP")

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    save(folder / "events.csv", ["client_id", "event_type", "start_date", "end_date"], events)
    save(folder / "charges.csv", ["charge_id", "client_id", "service_date", "code", "amount"], charges)
    save(folder / "answer_key.csv", ["kind", "client_id", "date"], answers)


def save(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(header)
        writer.writerows(rows)
