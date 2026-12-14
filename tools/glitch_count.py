"""Count one-frame picture glitches per scenario.

  py tools/glitch_count.py <rom> [--mode native|timed|real] [--scenario NAME ...]

Runs the tour with SNESRECOMP_GLITCH_DUMP on: the watcher keeps three
frames and writes <nn>_voor/glitch/na.png plus the sprite and video dumps
whenever a frame differs from both its neighbours by more than
SNESRECOMP_GLITCH_T pixels (default 400).  A flash is one such triple.

The count is the test: a defect-free run reports 0.  Gnat Attack's own
full-screen hit flash is a real picture change, so that scenario reports
a handful by design -- compare against its earlier count, not against 0.
"""
import os, sys, glob, shutil
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import canvas_tour  # noqa: E402

OUT = os.path.join(HERE, "..", "scratch", "glitch")
MODES = {"native": {"MP_NATIVE": "1"}, "timed": {"MP_TIMED": "1"}, "real": {"MP_REALFRAME": "1"}}


def count(rom, name, mode, thresh):
    d = os.path.join(OUT, mode, name)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)
    env = dict(MODES[mode])
    env["SNESRECOMP_GLITCH_DUMP"] = d + os.sep
    env["SNESRECOMP_GLITCH_T"] = str(thresh)
    canvas_tour.run(rom, canvas_tour.SCENARIOS[name], os.path.join(d, "shots"), extra_env=env)
    return name, len(glob.glob(os.path.join(d, "*_glitch.png")))


def main():
    args = sys.argv[1:]
    rom = [a for a in args if not a.startswith("--")][0]
    mode = args[args.index("--mode") + 1] if "--mode" in args else "native"
    thresh = int(args[args.index("--threshold") + 1]) if "--threshold" in args else 400
    names = [a for i, a in enumerate(args)
             if args[i - 1] == "--scenario"] or ["title", "canvas", "music", "draw", "stampedit"]
    with ThreadPoolExecutor(max_workers=min(len(names), os.cpu_count() or 2)) as pool:
        for name, n in pool.map(lambda n: count(rom, n, mode, thresh), names):
            print(f"{mode:7s} {name:10s} flitsen: {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
