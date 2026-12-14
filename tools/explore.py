#!/usr/bin/env python3
"""Free play without a player: seeded random clicks from every screen.

  tools/explore.py <pack dir | rom> first last [--actions N] [--jobs N]

Each seed is one run (scenario(seed) is the same list of clicks every time):
it opens a screen, then clicks, drags and waits at random. Run against an
asset pack it lists the seeds that read bytes the pack lacks
(scratch/explore/<seed>/pack_missing.txt).
"""
import argparse
import glob
import os
import random
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import canvas_tour                                              # noqa: E402

ROOT = os.path.dirname(HERE)
BAR = canvas_tour.MODE_BAR

# The screens a run starts on: the canvas, then each button of the mode bar.
STARTS = [[]] + [[BAR, (x, 212), ("wait", 200)] for x in (23, 55, 80, 102, 129, 150, 168, 192, 216)] + [
    [BAR, (129, 212), (138, 164), ("wait", 120)],               # colouring book
    [BAR, (80, 212), (80, 56), (128, 112), ("wait", 120)],      # animation editor
    [BAR, (129, 212), (138, 123), ("wait", 200)],               # load screen
]


def scenario(seed, actions=100):
    r = random.Random(seed)
    pts = list(STARTS[seed % len(STARTS)])
    for _ in range(actions):
        k = r.random()
        x, y = r.randrange(8, 249), r.randrange(24, 197)
        button = "R" if r.random() < 0.08 else "L"
        if k < 0.35:
            pts.append((x, r.choice((212, 212, 212, 200, 180)), button))
        elif k < 0.47:
            pts.append((x, 8, button))
        elif k < 0.82:
            pts.append((x, y, button))
        elif k < 0.92:
            pts.append(("drag", x, y, r.randrange(8, 249), r.randrange(24, 197)))
        else:
            pts.append(("wait", r.choice((60, 150, 400))))
    return pts


def run(rom, seed, actions=100, real=False, log=None, keep=False, root="explore"):
    out = os.path.join(ROOT, "scratch", root, str(seed))
    env = {"SNESRECOMP_PACK_REPORT": os.path.join(out, "pack_missing.txt")}
    if log:
        env["SNESRECOMP_ROMLOG"] = log
    canvas_tour.run(rom, scenario(seed, actions), out, real=real, extra_env=env)
    for p in glob.glob(os.path.join(out, "*.snap")):
        os.remove(p)
    miss = os.path.join(out, "pack_missing.txt")
    lines = open(miss).read().split("\n")[:-1] if os.path.exists(miss) else None
    shots = sorted(glob.glob(os.path.join(out, "*.png")))
    return seed, lines, len(shots)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rom")
    ap.add_argument("first", type=int)
    ap.add_argument("last", type=int)
    ap.add_argument("--actions", type=int, default=100)
    ap.add_argument("--jobs", type=int, default=2)
    a = ap.parse_args()
    rom = os.path.abspath(a.rom)
    with ThreadPoolExecutor(a.jobs) as pool:
        for seed, lines, shots in pool.map(lambda s: run(rom, s, a.actions), range(a.first, a.last + 1)):
            n = "no report" if lines is None else f"{sum(int(l.split()[1]) for l in lines)} bytes in {len(lines)} runs"
            print(f"seed {seed}: {shots} shots, missing {n}", flush=True)


if __name__ == "__main__":
    main()
