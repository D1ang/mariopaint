#!/usr/bin/env python3
"""Extract the game's assets from your own ROM into an asset pack.

The ROM catalogue (tools/rom_catalog.py, built from the ROM access logs)
says which parts of the ROM are graphics (DMA'd to video memory), palettes
(to colour memory) and sound (sent to the sound CPU by $01:DF25). This tool
copies exactly those parts out of the ROM you give it:

  python3 tools/extract_assets.py ROM [--catalog scratch/romlog/catalog.json]
                                      [--out scratch/assets]

Output (in --out, never in the repository):
  vram/<snes address>.bin    graphics, one file per DMA source
  cgram/<snes address>.bin   palettes
  apu/<snes address>.bin     sound driver, samples and songs
  data/<purpose>/<snes>.bin  data the code reads (pictures, tilemaps, tables),
                             grouped by what the reading code does with it
  native/<snes>.bin          data read only by the translated C code
  code/<snes>.bin            the code the game ran (for the emulator, which
                             still runs part of it); --no-code leaves these
                             out and the pack holds no CPU code of the game
                             that any run has executed. The handful of bytes
                             inside that code the translated C reads as data
                             (letter shapes, a few constants) are listed in
                             tools/code_reads.txt, measured by
                             tools/pack_check.py, and go to native/ instead.
  header/007FB0.bin          the cartridge header and vectors
  rest/<snes>.bin            every byte no log has seen read, bank by bank,
                             so that the pack is complete: pictures, sounds
                             and code the tour scenarios never reach
                             (--seen-only leaves these out, to find out what
                             a run needs beyond the logs)
  pack.idx                   for snesrecomp: the launcher can start from
                             the pack (give it this directory, not a ROM)
  manifest.json              per file: kind, SNES address, ROM offset,
                             length, DMA target, SHA-1; and the ROM's SHA-1

Nothing from the ROM is in this tool: it takes the ROM's bytes at the
catalogue's offsets. The ROM must be the one the catalogue was made from
(Mario Paint, Europe); its SHA-1 is checked.
"""
import argparse
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
ROM_SHA1 = "6d93da7773b2c121bc4e7a3edc38f29f546455e2"   # Mario Paint (Europe)
KINDS = ("vram", "cgram", "apu", "data", "code", "native")

# What the code that reads a data region does with it (from the C
# translations); regions read by other code are extracted as "other".
PURPOSE = {
    "01EC4B": "picture",     # coloring-book pictures, copied whole to the canvas ($7E:A000)
    "00C490": "tilemap",     # screen layouts, rows of tile words to $7E:2100
    "00C3DE": "tilemap",     # the canvas screen's layout
    "00C414": "tilemap",
    "00DE8E": "tilemap",     # to $7E:28C0
    "00DE46": "tilemap",
    "01E93A": "tilemap",     # music editor parts
    "00A25B": "tool",        # tool switch: per-tool graphics and colours
    "00A22D": "tool",
    "00B66C": "cursor",      # stamp editor / eraser cursors
    "00B6F4": "cursor",
    "01D259": "palette",     # the wave effect's palettes ($09AF)
    "01962C": "animation",   # animation scripts
    "01972D": "animation",
    "01F91E": "steps",       # $F825 step data
    "01F84F": "steps",
    "00FD83": "music",       # music editor data
}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rom")
    ap.add_argument("--catalog", default=os.path.join(ROOT, "scratch", "romlog", "catalog.json"))
    ap.add_argument("--out", default=os.path.join(ROOT, "scratch", "assets"))
    ap.add_argument("--seen-only", action="store_true")
    ap.add_argument("--no-code", action="store_true",
                    help="leave the game's executed code out of the pack")
    ap.add_argument("--code-reads", default=os.path.join(HERE, "code_reads.txt"),
                    help="ranges inside the code the translated C reads as data")
    a = ap.parse_args()

    rom = open(a.rom, "rb").read()
    sha = hashlib.sha1(rom).hexdigest()
    if sha != ROM_SHA1:
        sys.exit(f"extract_assets: this ROM's SHA-1 is {sha}, the catalogue was made from {ROM_SHA1}")
    cat = json.load(open(a.catalog))
    if cat.get("rom_size") not in (None, len(rom)):
        sys.exit("extract_assets: the catalogue is for a ROM of another size")

    files, total, dropped = [], {k: 0 for k in KINDS}, []
    for r in cat["regions"]:
        if r["kind"] not in KINDS:
            continue
        if a.no_code and r["kind"] == "code":
            dropped.append((r["offset"], r["length"]))
            continue
        off, length, snes = r["offset"], r["length"], r["snes"]
        if r["kind"] == "apu" and 0 < int(snes, 16) & 0x7FFF <= 2:
            # An upload set starts at bank:$8000 ($CC = $8000); its first
            # bytes may have been read by other code too, so the catalogue
            # can start the region a byte or two later.
            back = int(snes, 16) & 0x7FFF
            off, length, snes = off - back, length + back, f"{int(snes, 16) - back:06X}"
        blob = rom[off:off + length]
        sub = r["kind"]
        if sub == "data":
            sub = os.path.join("data", PURPOSE.get(r.get("reader", ""), "other"))
        rel = os.path.join(sub, f"{snes}.bin")
        path = os.path.join(a.out, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(blob)
        files.append({"file": rel.replace(os.sep, "/"), "kind": r["kind"], "snes": snes,
                      "rom_offset": off, "length": length, "target": r.get("target"),
                      "reader": r.get("reader"), "purpose": PURPOSE.get(r.get("reader", "")) if r["kind"] == "data" else None,
                      "sha1": hashlib.sha1(blob).hexdigest()})
        total[r["kind"]] += length
    # The cartridge header and vectors: read by the emulator, not by game
    # code, so not in the catalogue.
    hdr = rom[0x7FB0:0x8000]
    hpath = os.path.join(a.out, "header", "007FB0.bin")
    os.makedirs(os.path.dirname(hpath), exist_ok=True)
    open(hpath, "wb").write(hdr)
    files.append({"file": "header/007FB0.bin", "kind": "header", "snes": "00FFB0", "rom_offset": 0x7FB0,
                  "length": len(hdr), "target": None, "reader": None, "purpose": None,
                  "sha1": hashlib.sha1(hdr).hexdigest()})
    if a.no_code:
        # Bytes the translated C reads from inside the code: data the
        # assembler put between the instructions. Everything else of the
        # dropped code stays out of the pack for good.
        gaps = bytearray(len(rom))
        for off, length in dropped:
            gaps[off:off + length] = b"\x01" * length
        for e in files:
            gaps[e["rom_offset"]:e["rom_offset"] + e["length"]] = b"\x00" * e["length"]
        for line in open(a.code_reads):
            line = line.split("#")[0].split()
            if not line:
                continue
            off, length = int(line[0], 16), int(line[1])
            while length:                      # only the part no other file has
                if not gaps[off]:
                    off, length = off + 1, length - 1
                    continue
                n = 0
                while n < length and gaps[off + n]:
                    n += 1
                blob = rom[off:off + n]
                snes = f"{off >> 15:02X}{0x8000 | off & 0x7FFF:04X}"
                rel = f"native/{snes}.bin"
                os.makedirs(os.path.join(a.out, "native"), exist_ok=True)
                open(os.path.join(a.out, rel), "wb").write(blob)
                files.append({"file": rel, "kind": "native", "snes": snes, "rom_offset": off,
                              "length": n, "target": None, "reader": None, "purpose": None,
                              "sha1": hashlib.sha1(blob).hexdigest()})
                total["native"] += n
                off, length = off + n, length - n

    if not a.seen_only:
        have = bytearray(len(rom))
        for e in files:
            have[e["rom_offset"]:e["rom_offset"] + e["length"]] = b"\x01" * e["length"]
        for off, length in dropped:        # out on purpose, not "not seen yet"
            have[off:off + length] = b"\x01" * length
        total["rest"] = 0
        off = have.find(0)
        while off >= 0:
            bank_end = (off | 0x7FFF) + 1
            end = have.find(1, off, bank_end)
            end = bank_end if end < 0 else end
            blob = rom[off:end]
            snes = f"{off >> 15:02X}{0x8000 | off & 0x7FFF:04X}"
            rel = f"rest/{snes}.bin"
            os.makedirs(os.path.join(a.out, "rest"), exist_ok=True)
            with open(os.path.join(a.out, rel), "wb") as f:
                f.write(blob)
            files.append({"file": rel, "kind": "rest", "snes": snes, "rom_offset": off, "length": len(blob),
                          "target": None, "reader": None, "purpose": None,
                          "sha1": hashlib.sha1(blob).hexdigest()})
            total["rest"] += len(blob)
            off = have.find(0, end)
        # The pack must give back the ROM, byte for byte.
        image = bytearray(len(rom))
        for e in files:
            with open(os.path.join(a.out, e["file"]), "rb") as f:
                image[e["rom_offset"]:e["rom_offset"] + e["length"]] = f.read()
        if a.no_code:
            kept = sum(1 for off, length in dropped for _ in range(length))
            print(f"extract_assets: {kept} bytes of executed code left out of the pack")
        elif len(image) != len(rom) or hashlib.sha1(image).hexdigest() != sha:
            sys.exit("extract_assets: the pack does not give back the ROM")
    # pack.idx: what snesrecomp reads to build the ROM image from the pack.
    with open(os.path.join(a.out, "pack.idx"), "w") as f:
        f.write(f"size {len(rom)}\n")
        for e in files:
            f.write(f"{e['rom_offset']:06X} {e['length']} {e['file']}\n")
    with open(os.path.join(a.out, "manifest.json"), "w") as f:
        json.dump({"rom_sha1": sha, "files": files}, f, indent=1)
    print(f"extract_assets: {len(files)} files in {a.out}: " +
          ", ".join(f"{k} {n} bytes" for k, n in total.items()))


if __name__ == "__main__":
    main()
