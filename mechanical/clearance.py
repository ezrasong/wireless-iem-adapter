"""Static interval screen constrained to the current case.py design. No fit approval."""

from itertools import product
from pathlib import Path
import json
import csv

out = Path("mechanical")
src = "".join((out / "case.py").read_text().split())
for text in ["box(4.7,-49.85,-6.08,35,43,5)", "[3.15,40.15]", "[-51.35,-6.45]", "bot=-7.6"]:
    assert text in src
# Cell independent of CAD orientation. Allow pouch movement until a side stop.
stops = (40.15 - (3.15 + 1.1), 51.35 - 1.1 - 6.45)
metrics = {}
with (out / "pack-stack.csv").open("w", newline="") as f:
    w = csv.writer(f)
    w.writerow(
        "process solders_mm film_mm floor_error_mm pack_growth_mm residual_height_mm".split()
    )
    for process, wall in [("PA12", 1.15), ("FDM", 1.35)]:
        fit = json.loads((out / process / "receiver/fit.json").read_text())
        assert fit["wall_mm"] == wall and fit["volume_mm3"]["pack-envelope"] == 35 * 43 * 5
        opt = []
        for joint, film, err, growth in product(
            [0.2, 0.5, 0.8], [0.15, 0.3], [0, 0.25], [0, 0.3, 0.5]
        ):
            g = round(7.6 - wall - 5 - joint - film - err - growth, 3)
            opt.append(g)
            w.writerow([process, joint, film, err, growth, g])
        metrics[process] = dict(
            width_slack_mm=round(stops[0] - 35, 3),
            length_slack_mm=round(stops[1] - 43, 3),
            nominal_height_allowance_mm=round(7.6 - wall - 5, 3),
            minimum_stress_residual_mm=min(opt),
            scenarios_without_positive_clearance=sum(g <= 0 for g in opt),
            scenarios=len(opt),
        )
        assert min(opt) < 0 < max(opt)
        metrics[process]["controlled_process_residual_mm"] = round(
            7.6 - wall - 5 - 0.20 - 0.15 - 0.25 - 0.50, 3
        )
        assert (
            metrics[process]["controlled_process_residual_mm"] > 0
            and fit["volume_mm3"]["separator"] > 230
        )
(out / "clearance.json").write_text(json.dumps(metrics, indent=2) + "\n")
print("Nominal fit only. Stress screen includes collisions for both processes", metrics)
