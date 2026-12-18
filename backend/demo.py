"""A repeatable fictional ledger with ordinary spending and short transfer chains."""

from datetime import datetime, timedelta, timezone
from random import Random


def demo_rows():
    rng = Random(27)
    end = datetime(2026, 12, 16, 10, 0, tzinfo=timezone.utc)
    accounts = [f"AC-{number}" for number in rng.sample(range(1100, 9900), 120)]
    rows = []

    def add(time, sender, receiver, amount, channel):
        rows.append(dict(timestamp=time, sender=sender, receiver=receiver,
                         amount=amount, channel=channel))

    for day in range(14):
        # Most accounts send to a few familiar recipients.
        date = end - timedelta(days=day, hours=10)
        for _ in range(rng.randint(28, 56)):
            index = rng.randrange(len(accounts))
            offset = rng.choice([1, 2, 3, rng.randrange(4, 25)])
            receiver = accounts[(index + offset) % len(accounts)]
            time = date + timedelta(minutes=rng.randrange(570 if day == 0 else 1030))
            amount = round(rng.lognormvariate(8, 1.25), 2)
            add(time, accounts[index], receiver, amount, rng.choice(["UPI", "UPI", "IMPS", "NEFT"]))

        for burst in range(rng.randint(1, 3)):
            start = date + timedelta(minutes=rng.randrange(480 if day == 0 else 900))
            sender = rng.choice(accounts)
            recipients = rng.sample([a for a in accounts if a != sender], 5)
            for step, receiver in enumerate(recipients):
                add(start + timedelta(minutes=step * 5), sender, receiver,
                    rng.randrange(2200, 130000), "IMPS")

    # These transfers provide a small traceable example in the network view.
    examples = [
        (1350, "AC-4821", "AC-1094", 1550, "UPI"),
        (1080, "AC-7360", "AC-4821", 7600, "IMPS"),
        (890, "AC-1094", "AC-7360", 12900, "NEFT"),
        (55, "AC-4821", "AC-1094", 4320, "UPI"),
        (48, "AC-4821", "AC-3926", 2250, "UPI"),
        (37, "AC-4821", "AC-6152", 8700, "IMPS"),
        (21, "AC-4821", "AC-7360", 29400, "IMPS"),
        (16, "AC-7389", "AC-6622", 182500, "NEFT"),
        (13, "AC-9321", "AC-5509", 3450, "UPI"),
        (10, "AC-8827", "AC-1094", 41200, "IMPS"),
        (7, "AC-1094", "AC-5182", 870, "UPI"),
        (4, "AC-6740", "AC-4028", 12450, "NEFT"),
        (1, "AC-4821", "AC-1094", 248500, "RTGS"),
    ]
    for minutes, sender, receiver, amount, channel in examples:
        add(end - timedelta(minutes=minutes), sender, receiver, amount, channel)

    rows.sort(key=lambda row: row["timestamp"])
    for index, row in enumerate(rows, start=87001):
        row["id"] = f"TX-{index}"
    return rows
