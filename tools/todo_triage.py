"""What are the addresses that still count as 'todo'?

  py tools/todo_triage.py <rom>

The call-graph crawler lists an address as a routine when something jumps
or calls there. Not every such address is a routine: a loop label inside a
routine, the tail it branches to, or a table of data the crawler decoded as
code all end up in the same list. This walks every todo row of
docs/PROGRESS.md and says which it is:

  label   an instruction boundary inside the routine in front of it, and
          that routine has a C version: the code is translated already
  data    the bytes do not decode as code from the routine in front of it
  todo    a routine of its own, still to translate

The judgment is the disassembler's: decode from the nearest routine entry
ahead of the address, at both register widths, and see whether the walk
lands on the address before it hits a return.
"""
import os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
DIS = os.path.join(ROOT, "ext", "snesrecomp", "tools", "disasm65816.py")
ADDR = re.compile(r"\$([0-9A-F]{2}):([0-9A-F]{4})")
RET = re.compile(r"\b(RTS|RTL|RTI)\b")


def walk(addr, count=400, mx="00"):
    """Instruction addresses from `addr`, and where the first return is."""
    out = subprocess.run([sys.executable, DIS, os.environ["TRIAGE_ROM"], addr, str(count), mx],
                         capture_output=True, text=True).stdout.splitlines()
    seen, stop = [], None
    for line in out:
        m = ADDR.search(line)
        if not m:
            continue
        seen.append(f"{m.group(1)}:{m.group(2)}")
        if stop is None and RET.search(line):
            stop = len(seen)
    return seen, (stop if stop is not None else len(seen))


def looks_like_data(addr):
    """Bytes that do not read as code at either width: a BRK or COP in the
    first few instructions is the giveaway, since the game has none."""
    worst = []
    for mx in ("00", "30"):
        out = subprocess.run([sys.executable, DIS, os.environ["TRIAGE_ROM"], addr, "8", mx],
                             capture_output=True, text=True).stdout.splitlines()
        mn = [m.group(1) for m in (re.search(r"\$[0-9A-F]{2}:[0-9A-F]{4}\s+(?:[0-9A-F]{2} )+\s*([A-Z]{3})", l)
                                   for l in out) if m]
        worst.append(sum(1 for x in mn[:6] if x in ("BRK", "COP", "STP", "WAI")))
    return min(worst) >= 1


def main():
    os.environ["TRIAGE_ROM"] = sys.argv[1]
    rows = [l.split("|") for l in open(os.path.join(ROOT, "docs", "PROGRESS.md")) if l.startswith("| $")]
    status = {r[1].strip().lstrip("$"): r[2].strip() for r in rows}
    known = sorted(status)
    out = {}
    for a in [x for x in known if status[x] == "todo"]:
        bank = a.split(":")[0]
        before = [x for x in known if x.split(":")[0] == bank and x < a and status[x] != "todo"]
        verdict, host = "todo", None
        for p in reversed(before[-12:]):         # the entries in front of it
            for mx in ("00", "30"):
                seen, stop = walk(p, mx=mx)
                if a in seen[:stop]:
                    verdict, host = "label", p
                    break
            if host:
                break
        if verdict == "todo" and looks_like_data(a):
            verdict = "data"
        out[a] = (verdict, host)
    wide = max(len(a) for a in out)
    for a, (v, host) in sorted(out.items()):
        print(f"${a:<{wide}}  {v:5s}" + (f"  in ${host}" if host else ""))
    n = {v: sum(1 for x in out.values() if x[0] == v) for v in ("todo", "label", "data")}
    print(f"\n{n['todo']} echte routines, {n['label']} labels in vertaalde code, {n['data']} data")
    return 0


if __name__ == "__main__":
    sys.exit(main())
