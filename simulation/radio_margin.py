"""Deadline envelopes for lab.c. Explicit stress inputs, no on-target measurements."""

from pathlib import Path
from itertools import product
import csv


def margins(n, ramp, disable, poll, tx_work):
    period = n / 48000 * 1e6
    air = (18 + 4 * n) * 2.0
    timeout = n * 21 + 12
    # Host checks STATE before programming next TX. No credit for a delayed CPU.
    # RX arms after the last completed packet. After an erasure wait timeout from RXEN,
    # then compare old timeout vs capture-based expiry. Include poll delay detecting timeout.
    return [
        period - 18 - ramp - air - disable,
        18 - 3 - tx_work,
        period - air - disable - poll - ramp,
        2 * period - air - (disable + poll) - timeout - poll - (disable + poll) - ramp,
        period - air - 4 - poll - (disable + poll) - ramp,
    ]


with Path("simulation/radio-margin.csv").open("w", newline="") as f:
    w = csv.writer(f)
    w.writerow(
        "frames ramp_us disable_us poll_us tx_work_us tx_radio_slack_us tx_work_slack_us rx_slack_us old_rx_after_miss_slack_us rx_after_miss_slack_us".split()
    )
    for case in product([8, 10, 12], [30, 40, 50, 60], [2, 5], [2, 5, 10, 20], [6, 12, 18]):
        w.writerow([*case, *[round(t, 3) for t in margins(*case)]])
for n in (8, 12):
    print(
        "Assume ramp=40, disable=2, poll=5, tx_work=12 us. Slack TX radio/work, RX normal/legacy miss/capture miss",
        n,
        margins(n, 40, 2, 5, 12),
    )
assert margins(8, 40, 2, 5, 12)[-2] < 0 < margins(8, 40, 2, 5, 12)[-1]
assert margins(8, 40, 2, 20, 12)[-1] < 0
