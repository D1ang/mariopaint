"""Which ROM bytes does the game still read that an asset pack lacks?

  py tools/pack_check.py <pack dir> [--scenario NAME ...] [--jobs N] [--fresh]

Plays the tour scenarios in the fully-C build against the pack instead of
the ROM, with the pack reporter on, and merges every scenario's missing
ranges into scratch/packchk/missing.txt:

  <ROM offset> <length> <first reader>   (FFFFFF = translated C)

Each scenario's own report stays in scratch/packchk/<scenario>.txt and is
reused on the next run; --fresh throws those away. A pack that covers the
game reports nothing: that is the test for taking the code bytes out.
"""
import os, sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
import canvas_tour  # noqa: E402

OUT = os.path.join(ROOT, "scratch", "packchk")


def one(pack, name):
    rep = os.path.join(OUT, name + ".txt")
    if os.path.exists(rep):
        return name, rep, True
    tmp = rep + ".part"
    canvas_tour.run(pack, canvas_tour.SCENARIOS[name], os.path.join(OUT, name),
                    extra_env={"MP_NATIVE": "1", "SNESRECOMP_PACK_REPORT": tmp})
    os.replace(tmp, rep)
    return name, rep, False


def main():
    args = sys.argv[1:]
    pack = os.path.abspath([a for a in args if not a.startswith("--")][0])
    jobs = int(args[args.index("--jobs") + 1]) if "--jobs" in args else (os.cpu_count() or 2)
    names = [a for i, a in enumerate(args) if args[i - 1] == "--scenario"] or list(canvas_tour.SCENARIOS)
    os.makedirs(OUT, exist_ok=True)
    if "--fresh" in args:
        for n in names:
            if os.path.exists(os.path.join(OUT, n + ".txt")):
                os.remove(os.path.join(OUT, n + ".txt"))

    ranges = {}          # (offset, length) -> first reader
    with ThreadPoolExecutor(max_workers=max(1, min(jobs, len(names)))) as pool:
        for name, rep, cached in pool.map(lambda n: one(pack, n), names):
            lines = [l.split() for l in open(rep).read().splitlines() if l.strip()]
            for off, ln, who in lines:
                ranges.setdefault((int(off, 16), int(ln)), who)
            print(f"{name:12s} {len(lines):3d} gaten{' (hergebruikt)' if cached else ''}", flush=True)

    merged, total = [], 0
    for (off, ln), who in sorted(ranges.items()):
        if merged and off <= merged[-1][0] + merged[-1][1]:
            end = max(merged[-1][0] + merged[-1][1], off + ln)
            merged[-1][1] = end - merged[-1][0]
        else:
            merged.append([off, ln, who])
    with open(os.path.join(OUT, "missing.txt"), "w") as f:
        for off, ln, who in merged:
            total += ln
            f.write(f"{off:06X} {ln} {who}\n")
    print(f"\n{total} bytes in {len(merged)} gebieden ontbreken (scratch/packchk/missing.txt)")
    return 1 if merged else 0


if __name__ == "__main__":
    sys.exit(main())
