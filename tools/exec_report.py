"""Write docs/ROM_REMAINING.md: which ROM code still runs when the game is
played with the translated C code on.

  py tools/exec_report.py <rom> <log dir> [--run [--jobs N]]

The log dir holds SNESRECOMP_EXECLOG files (snesrecomp: recomp_interp.c) named
<anything>.nat.log (played as the launcher plays) and <anything>.rom.log (the
same run on the genuine ROM, MP_REALFRAME=1 MP_PROFILE=1, for comparison).
--run first makes the ones that are missing: every canvas tour scenario, the
untouched title screen and 12 runs of random play (tools/explore.py) with the C
code on, and the title screen and every fourth scenario on the ROM. Allow an
hour or more.

An instruction is counted at the routine that starts at or below it in its bank
(call-graph and C entry points), so code of a routine nobody knows yet is
counted at its neighbour. Loops that only wait for the next frame or for the
sound chip are counted apart: they are idle time, not work.
"""
import argparse
import contextlib
import glob
import io
import os
import re
import subprocess
import sys
from bisect import bisect_right
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "ext", "snesrecomp", "tools"))
import callgraph  # noqa: E402

# Load or compare from memory (opcode: instruction length).
POLL = {0xA5: 2, 0xAD: 3, 0xAF: 4, 0xC5: 2, 0xCD: 3, 0xCF: 4, 0x2C: 3, 0xAE: 3, 0xEC: 3}
BRANCH = {0x10, 0x30, 0x90, 0xB0, 0xD0, 0xF0}


def fmt(a):
    return f"${a >> 16:02X}:{a & 0xFFFF:04X}"


def sources():
    return "".join(open(f).read() for f in sorted(glob.glob(os.path.join(ROOT, "src", "recomp", "*.c"))))


def wait_loop(byte, a):
    """The addresses of a loop at a that can only end when someone else changes
    memory (the NMI handler, the sound chip): load or compare, perhaps an AND,
    and a branch back. Empty if there is no such loop at a."""
    if byte(a) not in POLL:
        return ()
    first = a + POLL[byte(a)]
    for mask in (0, 2, 3):                       # no AND, AND #imm8, AND #imm16
        if mask and byte(first) != 0x29:
            break
        b = first + mask
        if byte(b) in BRANCH and b + 2 + byte(b + 1) - 256 == a:
            return (a, first, b) if mask else (a, b)
    return ()


def make_logs(rom, logdir, jobs):
    import canvas_tour
    import explore
    names = list(canvas_tour.SCENARIOS)
    todo = [("idle", "title", m) for m in ("nat", "rom")]
    todo += [("tour", n, "nat") for n in names] + [("free", str(s), "nat") for s in range(1, 13)]
    todo += [("tour", n, "rom") for n in names[::4]]

    def run(job):
        kind, name, mode = job
        log = os.path.join(logdir, f"{kind}.{name}.{mode}.log")
        if os.path.exists(log):
            return
        env = {"SNESRECOMP_EXECLOG": log}
        if mode == "rom":
            env["MP_PROFILE"] = "1"              # the log needs the CPU hook
        out = os.path.join(ROOT, "scratch", "exec_runs", f"{kind}.{name}.{mode}")
        if kind == "idle":                       # long enough for the demos
            os.makedirs(out, exist_ok=True)
            if mode == "rom":
                env["MP_REALFRAME"] = "1"
            subprocess.run([os.path.abspath(canvas_tour.EXE), "--headless", rom], cwd=out,
                           env=dict(os.environ, SNESRECOMP_EXIT_FRAME="12000", **env), capture_output=True)
        else:
            points = canvas_tour.SCENARIOS[name] if kind == "tour" else explore.scenario(int(name))
            canvas_tour.run(rom, points, out, real=mode == "rom", extra_env=env)
        print("exec_report:", kind, name, mode, "ok" if os.path.exists(log) else "NO LOG",
              file=sys.__stderr__, flush=True)

    os.makedirs(logdir, exist_ok=True)
    with contextlib.redirect_stdout(io.StringIO()), ThreadPoolExecutor(jobs) as pool:
        list(pool.map(run, todo))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rom")
    ap.add_argument("logdir")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--jobs", type=int, default=2)
    a = ap.parse_args()
    rom, logdir = os.path.abspath(a.rom), os.path.abspath(a.logdir)
    if a.run:
        make_logs(rom, logdir, a.jobs)
    data = Path(rom).read_bytes()
    if len(data) % 1024 == 512:
        data = data[512:]

    def byte(a):
        return data[(((a >> 16) & 0x7F) << 15) | (a & 0x7FFF)]

    functions = callgraph.crawl(data)[0]
    src = sources()
    ported = {int(a, 16) for a in re.findall(r"func_table_register\(0x([0-9A-Fa-f]{6})", src)}
    mc = open(os.path.join(ROOT, "src", "main", "main.c")).read()

    def listed(name):
        t = mc[mc.index(name + "[] ="):]
        t = t[:t.index(";")]
        return {int(a, 16) for a in re.findall(r"([0-9A-F]{6})[LF]*", "".join(re.findall(r'"([^"]*)"', t)))}

    native, drivers = listed("k_verified"), listed("k_frame_drivers")
    results = {}
    prog = os.path.join(ROOT, "docs", "PROGRESS.md")        # status per routine
    for bank, addr, status in re.findall(r"^\| \$(\w\w):(\w{4}) \| (\w+) \|", open(prog).read(), re.M):
        results[int(bank + addr, 16)] = status

    runs = {m: sorted(glob.glob(os.path.join(logdir, f"*.{m}.log"))) for m in ("nat", "rom")}
    if not runs["nat"]:
        sys.exit(f"exec_report: no *.nat.log in {logdir}")
    count = {m: defaultdict(Counter) for m in runs}      # mode -> kind -> addr -> n
    seen = defaultdict(set)                              # addr -> native runs
    per_run = {}
    for mode, files in runs.items():
        for f in files:
            name = os.path.basename(f)[:-len(f".{mode}.log")]
            own = Counter()
            for line in open(f):
                kind, a, n = line.split()
                a, n = int(a, 16), int(n)
                count[mode][kind][a] += n
                if kind in "TI":
                    own[a] += n
                    if mode == "nat":
                        seen[a].add(name)
            per_run[name, mode] = own

    idle = set()
    for a in set(count["nat"]["T"]) | set(count["nat"]["I"]) | set(count["rom"]["T"]):
        if a & 0xFFFF >= 0x8000 and (a >> 16) < 0x70:
            idle.update(wait_loop(byte, a))

    def work(own):
        return sum(n for a, n in own.items() if a not in idle and (a & 0x7FFF0000) < 0x700000)

    nat = count["nat"]["T"] + count["nat"]["I"]
    # The call graph also decodes some data as calls: an unported entry only
    # counts if some run executed its first instruction.
    ran = set(nat) | set(count["rom"]["T"])
    entries = sorted(ported | set(count["nat"]["E"]) | (functions & ran))
    # Long steps the C code hands to the ROM from a JSL: (routine, JSL site).
    long_steps = {int(a, 16): int(s, 16) for a, s in
                  re.findall(r"rom_jsl\(0x([0-9A-Fa-f]+), 0x([0-9A-Fa-f]+)\)", src)}

    def owner(a):
        i = bisect_right(entries, a) - 1
        return entries[i] if i >= 0 and entries[i] >> 16 == a >> 16 else a & 0xFF0000

    routines = defaultdict(list)
    for a in nat:
        if a not in idle:
            routines[owner(a)].append(a)

    def category(r, addrs):
        if r in drivers:
            return "driver"
        if r in native or r in long_steps:
            return "handed"
        if r not in ported:
            return "todo"
        return "unverified"

    titles = {
        "unverified": ("C exists, not used: differs or unchecked", "the ROM runs the whole routine"),
        "todo": ("No C version", "has to be translated"),
        "driver": ("Frame drivers", "wait for the next frame on the ROM, on purpose"),
        "handed": ("Handed to the ROM by native routines",
                   "wait loops and long steps the C code gives back, or code jumped into past the entry"),
    }

    both = [n for n, m in per_run if m == "rom" and (n, "nat") in per_run]
    w_rom = sum(work(per_run[n, "rom"]) for n in both)
    w_nat = sum(work(per_run[n, "nat"]) for n in both)
    shares = sorted((100 * work(per_run[n, "nat"]) / work(per_run[n, "rom"]), n) for n in both)
    total = sum(nat[a] for a in nat)
    idle_n = sum(nat[a] for a in nat if a in idle)

    rows = []
    for r, addrs in routines.items():
        rows.append((category(r, addrs), r, len(addrs), sum(nat[a] for a in addrs),
                     len(set().union(*(seen[a] for a in addrs))), min(addrs), results.get(r, "")))
    work_total = sum(x[3] for x in rows)

    out = ["# ROM code that still runs", "",
           "Generated by `tools/exec_report.py` from execution logs. Do not edit by hand.", "",
           f"{len(runs['nat'])} runs with the C code on, {len(both)} of them repeated on the genuine ROM.",
           "Only what these runs reached is listed; code behind a screen or a choice",
           "none of them made is not.", "",
           "## Summary", "",
           f"- Instructions the emulated CPU still runs, wait loops left out: "
           f"in the middle run **{shares[len(shares) // 2][0]:.1f}%** of what the genuine ROM needs "
           f"(lowest {shares[0][0]:.1f}% `{shares[0][1]}`, highest {shares[-1][0]:.1f}% `{shares[-1][1]}`; "
           f"all {len(both)} runs added up {100 * w_nat / w_rom:.1f}%)." if shares else "",
           f"- Of all instructions it runs with the C code on, {100 * idle_n / total:.1f}% are wait loops.",
           f"- {len(routines)} routines have at least one instruction run from the ROM "
           f"({len(nat)} instruction addresses).", "",
           "| Group | Routines | Instruction addresses | Share of remaining ROM work | Why |", "|---|---|---|---|---|"]
    for c, (title, why) in titles.items():
        rs = [x for x in rows if x[0] == c]
        out.append(f"| {title} | {len(rs)} | {sum(x[2] for x in rs)} | "
                   f"{100 * sum(x[3] for x in rs) / max(work_total, 1):.1f}% | {why} |")
    out.append("")
    for c, (title, why) in titles.items():
        rs = sorted((x for x in rows if x[0] == c), key=lambda x: -x[3])
        if not rs:
            continue
        note = {"unverified": ["Status is that of docs/PROGRESS.md; a routine marked verified here passes",
                               "the check but is left out on purpose (conformance.py: NOT_TIMED).", ""]}.get(c, [])
        out += [f"## {title}", "", *note,
                "| Routine | Status | Addresses run | Times run | Runs | First address run |", "|---|---|---|---|---|---|"]
        for _, r, n, times, nr, first, st in rs:
            out.append(f"| {fmt(r)} | {st or '-'} | {n} | {times} | {nr} | {fmt(first)} |")
        out.append("")

    waiting = sorted({owner(a) for a in nat if a in idle} - set(routines))
    if waiting:
        out += ["## Routines whose only ROM code is a wait loop", "",
                "No work, so not counted above, but each needs a wait of its own in C before",
                "the emulated CPU can go.", "",
                ", ".join(fmt(a) for a in waiting), ""]

    unchecked = count["nat"]["C"]
    out += ["## C code that runs without having been checked", "",
            "Called from a native routine but not itself on the verified list. Its effect",
            "is checked only as part of the callers that were.", "",
            "| Routine | Status | Calls |", "|---|---|---|"]
    for a, n in sorted(unchecked.items(), key=lambda x: -x[1]):
        out.append(f"| {fmt(a)} | {results.get(a, '-')} | {n} |")
    out += ["", "## Routines native code hands to the interpreter", "",
            "| Routine | Calls |", "|---|---|"]
    for a, n in sorted(count["nat"]["E"].items(), key=lambda x: -x[1]):
        out.append(f"| {fmt(a)} | {n} |")
    out.append("")
    Path(os.path.join(ROOT, "docs", "ROM_REMAINING.md")).write_text("\n".join(out))
    print("\n".join(out[:20]))
    for c in titles:
        print(c, [(fmt(x[1]), x[2], x[3]) for x in sorted((x for x in rows if x[0] == c), key=lambda x: -x[3])[:12]])
    print("unchecked", len(unchecked), "interp", len(count["nat"]["E"]))


if __name__ == "__main__":
    main()
