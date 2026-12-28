"""Approximate signal conductor loss from router segments. Excludes return, pads and joints."""

from pathlib import Path
from math import hypot
from collections import defaultdict
from heapq import heappush, heappop
import json
import sys

a10 = "a10" in sys.argv
bench = "bench" in sys.argv
path = Path("hardware/bench_rx10" if a10 else "hardware/bench_rx" if bench else "hardware/receiver")
pads = {
    r + "." + i: (float(x), float(y))
    for r, i, _, x, y, *_ in (l.split() for l in (path / "pads.txt").read_text().splitlines())
}
graph = defaultdict(lambda: defaultdict(list))


def edge(net, a, b, length, r):
    graph[net][a].append((b, length, r))
    graph[net][b].append((a, length, r))


for l in (path / "routes.txt").read_text().splitlines():
    net, z, *row = l.split()
    x, y, u, v, w = map(float, row)
    if z == "2":
        edge(net, ("0", x, y), ("1", x, y), 0, 17.2 / 20 * 1.6 / (3.14159 * 0.2))
    else:
        assert z != "3" or net not in ["BL", "BR", "PRELEFT", "PRERIGHT", "LEFT", "RIGHT"]
        length = hypot(u - x, v - y)
        edge(net, (z, x, y), (z, u, v), length, 17.2 / 35 * length / w)


def segment(net, orig, dest):
    g = graph[net]

    def nearest(pin):
        dist, node = min(
            (hypot(x - pads[pin][0], y - pads[pin][1]), (z, x, y)) for z, x, y in g if z == "0"
        )
        assert dist < 0.04, (net, pin, dist)
        return node

    q = [(0.0, 0.0, 0, nearest(orig))]
    visited = set()
    goal = nearest(dest)
    while q:
        r, d, c, a = heappop(q)
        if a in visited:
            continue
        if a == goal:
            return dict(mOhm=r, length_mm=d, vias=c)
        visited.add(a)
        for b, mm, loss in g[a]:
            heappush(q, (r + loss, d + mm, c + (mm == 0), b))
    raise ValueError(net)


data = {}
for name, op, rs, k, pin in [("LEFT", "9", "R12", "K1", "T"), ("RIGHT", "7", "R13", "K2", "R1")]:
    parts = {
        "amp": segment("B" + name[0], "U4." + op, rs + ".1"),
        "sense": segment("PRE" + name, rs + ".2", k + ".4"),
        "jack": segment(name, k + ".3", "J2." + pin),
    }
    parts["total_ohms_typ_excluding_return_contacts_solder"] = (
        0.32 + sum(v["mOhm"] for v in parts.values()) * 0.001
    )
    data[name] = parts
data["basis"] = (
    "17.2 nOhm m, 35um external, 20um plating, 1.6mm board, 0.2mm via. Rounded route nodes and 0.22 ohm typical switch."
)
Path(
    "simulation/output-a10.json"
    if a10
    else "simulation/output-bench.json"
    if bench
    else "simulation/output-path.json"
).write_text(json.dumps(data, indent=2) + "\n")
print(data)
