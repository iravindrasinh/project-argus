"""Convert payments into model inputs using only earlier sender activity."""

from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field
from datetime import timedelta, timezone
from itertools import groupby


INDIA = timezone(timedelta(hours=5, minutes=30))
HOUR = timedelta(hours=1)
FEATURES = (
    "Amount",
    "Transfers in 1h",
    "Recipients in 1h",
    "New beneficiary",
    "Late hours",
    "Amount vs average",
)


@dataclass
class SenderHistory:
    recent: deque = field(default_factory=deque)
    recipients: Counter = field(default_factory=Counter)
    known: set = field(default_factory=set)
    total: float = 0
    count: int = 0

    def features(self, payment):
        now = payment["timestamp"]
        while self.recent and now - self.recent[0][0] > HOUR:
            _, account = self.recent.popleft()
            self.recipients[account] -= 1
            if self.recipients[account] == 0:
                del self.recipients[account]

        amount = float(payment["amount"])
        # Shift the clock only. This also works at the limits of datetime's year range.
        clock = timedelta(hours=now.hour, minutes=now.minute, seconds=now.second)
        india_time = (clock - now.utcoffset() + INDIA.utcoffset(None)) % timedelta(days=1)
        # Zero marks a missing comparison on a sender's first payment.
        ratio = amount / (self.total / self.count) if self.count else 0
        return (
            amount,
            len(self.recent),
            len(self.recipients),
            payment["receiver"] not in self.known,
            india_time < timedelta(hours=6),
            ratio,
        )

    def record(self, payment):
        receiver = payment["receiver"]
        self.recent.append((payment["timestamp"], receiver))
        self.recipients[receiver] += 1
        self.known.add(receiver)
        self.total += float(payment["amount"])
        self.count += 1


def build_features(rows):
    histories = defaultdict(SenderHistory)
    result = [None] * len(rows)
    ordered = sorted(enumerate(rows), key=lambda item: item[1]["timestamp"])
    for _, group in groupby(ordered, key=lambda item: item[1]["timestamp"]):
        # Payments with identical timestamps cannot reveal one another.
        simultaneous = list(group)
        for index, payment in simultaneous:
            result[index] = histories[payment["sender"]].features(payment)
        for _, payment in simultaneous:
            histories[payment["sender"]].record(payment)
    return result
