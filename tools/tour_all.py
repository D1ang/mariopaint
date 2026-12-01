"""Run tools/tour_check's comparison over every scenario, resumably.

  py tools/tour_all.py <rom> [--budget SEC] [--jobs N]

One result file per scenario in scratch/tour_all, so a run that hits the
budget can simply be started again; prints the scenarios that differ.
"""
import json, os, sys, time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import canvas_tour, tour_check  # noqa: E402

OUT = os.path.join(HERE, "..", "scratch", "tour_all")


def main():
    args = sys.argv[1:]
    rom = [a for a in args if not a.startswith("--")][0]
    budget = float(args[args.index("--budget") + 1]) if "--budget" in args else 540
    jobs = int(args[args.index("--jobs") + 1]) if "--jobs" in args else (os.cpu_count() or 2)
    os.makedirs(OUT, exist_ok=True)
    todo = [n for n in canvas_tour.SCENARIOS
            if not os.path.exists(os.path.join(OUT, n + ".json"))]
    start = time.time()

    def one(name):
        if time.time() - start > budget:
            return
        name, total, bad = tour_check.check(rom, name)
        json.dump({"total": total, "bad": bad},
                  open(os.path.join(OUT, name + ".json"), "w"))
        print("tour_all:", name, "ok" if total and not bad else "DIFFER",
              file=sys.__stderr__, flush=True)

    with ThreadPoolExecutor(max_workers=max(1, min(len(todo) or 1, jobs))) as pool:
        list(pool.map(one, todo))

    done, bad_any = {}, False
    for n in canvas_tour.SCENARIOS:
        p = os.path.join(OUT, n + ".json")
        if os.path.exists(p):
            done[n] = json.load(open(p))
    for n, r in done.items():
        if r["bad"] or not r["total"]:
            bad_any = True
            print(f"{n:12s} {len(r['bad'])} differ: " + ", ".join(r["bad"][:4]))
    print(f"tour_all: {len(done)}/{len(canvas_tour.SCENARIOS)} scenarios checked, "
          f"{sum(1 for r in done.values() if r['bad'] or not r['total'])} with differences")
    return 1 if bad_any else 0


if __name__ == "__main__":
    sys.exit(main())
