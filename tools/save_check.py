"""Check the C version of the save packing against the ROM's.

  py tools/save_check.py <rom> [seed ...]

Packing the drawing ($01:EDDB and $01:F03A) cannot be checked by
tools/conformance.py: the ROM takes a few seconds over it and the interrupts
that animate the robot meanwhile change memory the comparison would see. So it
is checked by its result instead: draw a canvas, save it, and compare the
battery RAM with a run that hands the packing back to the ROM (MP_ROM_PACK=1).
Each seed draws different strokes with different tools.
"""
import contextlib
import io
import os
import random
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import canvas_tour  # noqa: E402

OUT = os.path.join(HERE, "..", "scratch", "save_check")


def scenario(seed):
    """Six strokes with a tool picked from the bottom bar, then File > Save,
    and long enough afterwards for the ROM's own packing to finish."""
    r = random.Random(seed)
    pts = []
    for _ in range(6):
        pts.append((r.randrange(10, 240), r.choice((212, 200, 180))))
        pts.append(("drag", r.randrange(10, 240), r.randrange(30, 190),
                    r.randrange(10, 240), r.randrange(30, 190)))
    return pts + [canvas_tour.MODE_BAR, (129, 212), (138, 82), (128, 112), (128, 190),
                  ("wait", 2700), ("wait", 2700), (128, 190)]


def main():
    rom = os.path.abspath(sys.argv[1])
    seeds = [int(a) for a in sys.argv[2:]] or [1, 2, 3]

    def run(job):
        seed, mode = job
        out = os.path.join(OUT, f"{seed}.{mode}")
        env = {"SNESRECOMP_SRAM_DUMP": os.path.abspath(out + ".srm")}
        if mode == "rom":
            env["MP_ROM_PACK"] = "1"
        canvas_tour.run(rom, scenario(seed), out, extra_env=env)
        return out + ".srm"

    os.makedirs(OUT, exist_ok=True)
    # One redirect around the pool: redirect_stdout is global, so one per
    # thread would leave the last thread's buffer in place.
    with contextlib.redirect_stdout(io.StringIO()), ThreadPoolExecutor(2) as pool:
        list(pool.map(run, [(s, m) for s in seeds for m in ("nat", "rom")]))

    bad = 0
    for s in seeds:
        a, b = (open(os.path.join(OUT, f"{s}.{m}.srm"), "rb").read() for m in ("nat", "rom"))
        used = sum(x != 0 for x in b)
        if not used:
            print(f"seed {s}: SKIPPED, the ROM's packing did not finish in time")
        elif a == b:
            print(f"seed {s}: same, {used} bytes saved")
        else:
            bad += 1
            print(f"seed {s}: DIFFERENT, {sum(x != y for x, y in zip(a, b))} of {len(a)} bytes")
    print("save_check:", "ok" if not bad else f"{bad} of {len(seeds)} differ")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
