# What is in the asset pack

Built by `tools/make_assets.py`. The `.bin` files are the ROM's own bytes:
together with `pack.idx` they give the game back exactly what the cartridge
held, minus the code (see `--no-code` and `tools/code_reads.txt`). The files
under `png/`, `wav/` and `palettes.json` are conversions for people to look
at and listen to; the game does not read them.

## The pack itself

| kind | files | KiB |
|---|---:|---:|
| rest | 1025 | 443.5 |
| apu | 6 | 222.8 |
| data | 1728 | 162.3 |
| vram | 19 | 145.8 |
| cgram | 1 | 1.0 |
| native | 357 | 0.9 |
| header | 1 | 0.1 |

`data/` is split by the routine that reads it, so the folder says what the
bytes are for:

| group | files | KiB |
|---|---:|---:|
| picture | 5 | 96.0 |
| tool | 29 | 21.9 |
| tilemap | 9 | 16.8 |
| other | 449 | 10.7 |
| steps | 199 | 7.9 |
| cursor | 29 | 4.9 |
| animation | 951 | 3.2 |
| palette | 1 | 0.5 |
| music | 56 | 0.4 |

## What has been converted

- 4 drawings (png/picture_*.png)
- 126 sound samples (wav/<snes>/sample_NN.wav)
- 1 the colours (png/palettes.png, palettes.json)
- 19 tile sheets from VRAM (png/vram_*.png)
- 26 tool graphics (png/tool_*.png)

The four drawings are the colouring pages the game ships with: they sit in
the ROM as 768 tiles of 4bpp, which is the 256x192 canvas with the tool bar
under it, and `png/picture_*.png` shows them whole.

Tile sheets carry no colours of their own -- a palette is chosen at the
moment the game draws them -- so they are written in a grey ramp of the tile
values. A sheet that looks like noise is a blob that is not graphics: the
group it sits in is named after its reader, not after its format.

## Not converted yet

`data/animation`, `data/steps`, `data/music` and `data/other` are tables of
numbers: frame lists, step counts, sound commands. They are complete in the
pack, but nothing reads them into a friendlier shape yet.
