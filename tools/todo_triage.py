"""What are the addresses that still count as 'todo'?

  py tools/todo_triage.py <rom> [--jobs N]

The call-graph crawler lists an address as a routine when something jumps
or calls there. Not every such address is a routine: a loop label inside a
routine, a tail it branches to, data the crawler decoded as code, and even
the middle of an instruction all end up in the same list. This walks every
todo row of docs/PROGRESS.md and judges it on the evidence:

  RAM        below $8000, so not in the cartridge at all. The ROM really
             does call two of those ("JSR $05AD"), so the game copies code
             into RAM; those calls are never taken -- the build without the
             emulated 65816 stops with exit(3) on a call to an address with
             no C version, and all 92 scenarios run there without one.
  routine    the start of a code region the game has executed, the target
             of a real JSR/JSL/JMP instruction in that code, or a hardware
             vector (named in the vector table rather than called).
  label      an instruction boundary inside executed code with nothing
             calling it: a branch target inside a routine already
             translated.
  los        not an instruction boundary in executed code: data, or the
             middle of an instruction.

The call evidence comes from decoding every executed code region and
reading the jump instructions out of the disassembly. A byte search for
"20 xx yy" finds those bytes across instruction boundaries too, and that
produced two dozen call sites which do not exist -- $00:F000 appeared to
have 23 callers and has none.

A routine reached only through a jump table shows up here as `label` or
`los`, because an indirect jump names no address. The runtime check above
is what covers that case.
"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
DIS = os.path.join(ROOT, "ext", "snesrecomp", "tools", "disasm65816.py")
CAT = os.path.join(ROOT, "scratch", "romlog", "catalog.json")
JUMP = re.compile(r"\$([0-9A-F]{2}):([0-9A-F]{4})\s+(?:[0-9A-F]{2} )+\s*(JSR|JSL|JMP|JML)\s+\$([0-9A-F]{4,6})")
ADDR = re.compile(r"\$([0-9A-F]{2}):([0-9A-F]{4})")
VECTORS = {"00:80AE": "COP", "00:80AF": "IRQ", "00:80D4": "NMI"}


def off_of(a):
    bank, addr = a.split(":")
    return (int(bank, 16) << 15) | (int(addr, 16) & 0x7FFF)


def snes(off):
    return f"{off >> 15:02X}:{0x8000 | (off & 0x7FFF):04X}"


def region_scan(rom, reg):
    """Jump targets and instruction boundaries of one executed code region."""
    off, length = reg
    out = subprocess.run([sys.executable, DIS, rom, snes(off), str(max(8, length // 2 + 8)), "00"],
                         capture_output=True, text=True).stdout
    inside = lambda a: off <= off_of(a) < off + length
    bounds = {f"{m.group(1)}:{m.group(2)}" for m in ADDR.finditer(out)}
    calls = []
    for m in JUMP.finditer(out):
        bank, addr, op, tgt = m.groups()
        if not inside(f"{bank}:{addr}"):
            continue                       # the decode ran past this region
        target = f"{tgt[:2]}:{tgt[2:]}" if len(tgt) == 6 else f"{bank}:{tgt}"
        calls.append((target, f"{op} ${bank}:{addr}"))
    return calls, {b for b in bounds if inside(b)}


def main():
    rom = [a for a in sys.argv[1:] if not a.startswith("--")][0]
    jobs = int(sys.argv[sys.argv.index("--jobs") + 1]) if "--jobs" in sys.argv else 4
    cat = json.load(open(CAT))
    regions = [(r["offset"], r["length"]) for r in cat["regions"] if r["kind"] == "code"]
    starts = {snes(o) for o, _ in regions}

    calls, bounds = {}, set()
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for cs, bs in pool.map(lambda r: region_scan(rom, r), regions):
            bounds |= bs
            for target, site in cs:
                calls.setdefault(target, set()).add(site)

    rows = [l.split("|") for l in open(os.path.join(ROOT, "docs", "PROGRESS.md")) if l.startswith("| $")]
    todo = [r[1].strip().lstrip("$") for r in rows if r[2].strip() == "todo"]
    tally = {}
    for a in todo:
        if int(a.split(":")[1], 16) < 0x8000:
            verdict, why = "RAM", "niet in de cartridge"
        elif a in starts:
            verdict, why = "routine", "begin van een uitgevoerde coderegio"
        elif a in calls:
            verdict, why = "routine", ", ".join(sorted(calls[a])[:3])
        elif a in VECTORS:
            verdict, why = "routine", f"{VECTORS[a]}-vector"
        elif a in bounds:
            verdict, why = "label", "instructiegrens binnen vertaalde code"
        else:
            verdict, why = "los", "geen instructiegrens in uitgevoerde code"
        tally[verdict] = tally.get(verdict, 0) + 1
        print(f"${a}  {verdict:7s} {why}")
    print("\n" + ", ".join(f"{n} {k}" for k, n in sorted(tally.items(), key=lambda x: -x[1])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
