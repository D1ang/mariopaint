# What the game asks of the chips

Measured with SNESRECOMP_REG_LOG over all 92 tour scenarios: every write
the translated C makes to a hardware register, with the distinct values.
Only the banks where those addresses are registers count ($00-$3F, $80-$BF);
in $7E/$7F the same addresses are WRAM, and the canvas lives there.

This is the scope of a native PPU, DMA and APU: a register that never sees
a write needs no code, and a feature whose register only ever takes 0 needs
none either.

- PPU registers written: **56 of 256**
- $4200-$42FF written: **14**
- DMA channel registers ($43xx): **22**

## The features that decide the size of a native renderer

| register | what | writes | values |
|---|---|---:|---|
| $2105 | BG mode | 293,964 | 09,0A |
| $2106 | mosaic | 293,964 | 00,02,12,22,32,42 |
| $211A | mode 7 | 293,964 | 00 |
| $2123 | window BG1/BG2 | 294,155 | 00,02,03,22 |
| $2124 | window BG3/BG4 | 294,155 | 00,02 |
| $2125 | window obj/colour | 294,155 | 00 |
| $212C | main screen layers | 294,077 | 04,06,11,13,16,17 |
| $212D | sub screen layers | 293,964 | 00,13 |
| $212E | window on main | 294,077 | 04,13,16,17 |
| $212F | window on sub | 293,964 | 13 |
| $2130 | colour math | 293,964 | 00,30 |
| $2131 | colour math target | 293,964 | 00,02 |
| $2132 | fixed colour | 293,964 | E0,E1,E2,E3,E4,E5 |
| $2133 | screen mode | 294,057 | 00 |

What that says:

- **Modes 1 and 2 only** ($2105 takes 09 and 0A). Mode 7 is written with 0
  and nothing else, so the whole mode-7 path -- the matrix, the per-line
  transform -- is not needed.
- **Mosaic is used** on one layer, with the size changing: that is the
  zoom-out the game does.
- **One window** is used, on the main screen ($212E) and the sub screen.
- **Colour math is used**, but only in its simple form: $2130 is either off
  or 30, $2131 either 0 or 02.
- Sprites, both tile sizes, and the usual scroll and tilemap registers are
  all in play, as expected.

## What a native PPU does not have to carry

Everything the game never writes: mode 7 in any form, the colour-math
half/divide modes beyond the two values above, the windows it leaves at
zero, and the 200 registers that see no write at all.
