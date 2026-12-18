# Getting LakeSnes out

The picture, the DMA, the controllers and the sound mixer are this
project's own code, and the 65816 in the cartridge is translated C. What is
still borrowed is the vendored emulator the project started against,
LakeSnes, and the point of this document is to get rid of it: what is left,
in what order it goes, and why that order.

The switches that already did this for other units are the pattern. Each is
`SNESRECOMP_EMULATED_<unit>`, each defaults to ON so the vendored version
can still be built and held against ours, and OFF puts our file in its
place. Nothing is replaced until the same two oracles say the result has not
changed: the 1448 screenshots of the tour, and the sample streams of the
five sound scenarios.

## What is still LakeSnes

In the build that ships -- no emulated 65816, our own DMA, picture,
controllers and mixer:

| file | lines | what it is | state |
|---|---|---|---|
| `spc.c` | 1738 | the sound chip's processor | driver translated routine by routine, 38 of 49 |
| ~~`snes.c`~~ | ~~594~~ | the machine: bus, cycle and line timing, interrupts, the catch-up between the two processors | **replaced** by `src/machine_native.c` |
| ~~`statehandler.c`~~ | ~~258~~ | writing the machine's state out | **replaced** by `src/state_native.c` |
| ~~`apu.c`~~ | ~~228~~ | the sound chip's shell: three timers, four ports, the clock | **replaced** by `src/apu_native.c` |
| ~~`cart.c`~~ | ~~368~~ | the mapper, for every cartridge type there is | **replaced** by `src/cart_native.c` |
| ~~`snes_other.c`~~ | ~~346~~ | loading a rom, the input setters, the state calls | **replaced** by `src/rom_native.c` |
| ~~`dsp1.c`~~ | ~~1430~~ | the DSP-1 coprocessor | **gone**: not in this cartridge |
| ~~`gsu.c`~~ | ~~1474~~ | the SuperFX | **gone**: not in this cartridge |

## The order, and why

**The cartridge first, because it was the cheapest ground.** Nearly half of
what was left -- 2904 lines, 101 functions -- emulated a SuperFX and a
DSP-1 that this cartridge does not contain. They were in the program
because the mapper branched on cartridge types, and our own bus still had
three SuperFX entry points that nothing had ever called. Mario Paint is a
plain LoROM cartridge of 1 MiB with 32 KiB of battery-backed RAM, so that is
what `cart_native.c` maps and nothing else; a cartridge of another type is
reported rather than guessed at. The one call `snes.c` still makes into the
DSP-1 is answered by a function that says so, because a cartridge type that
cannot occur should not be served quietly.

`rom_native.c` went with it. LakeSnes reads the header at six possible
places and scores each on a dozen guesses, because it does not know what it
is being handed; this program does, so the header is read where it is and
checked -- LoROM, a checksum that is its own complement, a reset vector
inside the rom, no coprocessor -- and anything else is refused with the
reason.

One difference from the vendored mapper was left in on purpose. Its write
path tested `bank > 0xF0` where its read path tested `bank >= 0xF0`, so
writes to bank `$F0` went nowhere. The hardware maps that bank like the
others, and ours does. It cannot show: the game only ever reaches its
battery-backed RAM through bank `$70`, which was measured rather than
assumed.

**The sound chip's processor last**, because it is the one piece that
cannot simply be rewritten: writing our own would be emulation again. It
goes only when the whole driver is translated, which is what
`docs/SOUND_DRIVER.md` tracks.

**The machine in between.** `apu.c` went next, and measuring what the
driver asks of it was worth more than the file itself. Over the music,
letters and gnat scenarios it reads timer 0's counter 4505969 times -- that
counter is the driver's heartbeat -- and writes the mixer's two registers
877140 times and the four ports 400268 times. Timer 1 and timer 2 are never
switched on, the two free bytes at $F8/$F9 are never touched, and neither is
the test register at $F0. All three timers are implemented anyway, because
they cost ten lines, but a second timer coming on now says so once, since
that would mean the measurement was wrong.

That table also settled a thing that had looked odd: the reads of the
write-only registers match their writes exactly. They are not the driver
asking anything -- a store on this processor reads its destination before
writing it, so every write to a write-only register drags a read along.

`statehandler.c` went with it. It has one real
requirement: F5 and F8 write a state to `smk_state.sav` and read it back, so
a state saved by one build has to load in the next. Within a single run it
is also what the harness that checks translated routines against the chip
leans on -- it saves a state before every routine it tries.

A state has no table of contents. Every part of the machine hands its
variables over in order and they land one after another, least significant
byte first, so the order the machine is walked in *is* the format. Moving a
single byte would make every state ever saved unreadable, and quietly --
and nothing checked that. `tools/state_probe.c` does now: it lays every kind
of value the writer handles down and prints the bytes, so the same program
built against either writer has to produce the same file. It does, 307322
bytes of it, and every value comes back as it went in.

Three things in ours differ, none of them in the bytes. `sh_handleFloats`
is gone, because nothing ever called it and it read a float out of a byte
array through a cast, which is not something a compiler has to allow.
`sh_handleDoubles` stays -- the machine keeps the sound chip's catch-up in
one -- but copies the bytes instead of casting them. And reading past the
end of a state used to return zeroes behind a comment saying it should
never happen; now it says so, because a truncated state that loads quietly
is worse than one that refuses.

`snes.c` is the delicate one: the line and frame timing, and the catch-up between the two
processors that the boundary rule in `docs/SOUND_DRIVER.md` depends on.

## Netplay

Gone, along with it. `mp_session.c` and its header were 368 lines of
lockstep play over TCP, and the only thing that could start a session was
the Multiplayer menu -- which this game never showed, because `main.c` has
always declared one player and no multiplayer, and which went entirely when
the menu bar did. With the session unreachable, everything hanging off it
was dead too: the per-frame input exchange, the state blob the host sends a
joining client, the WRAM checksum for spotting the two sides drifting apart,
the Multiplayer window, and the socket library the build linked on Windows
for it. 476 lines in all.

The save states themselves stay. They are not netplay: F5 and F8 write and
read `smk_state.sav`, and the harness uses them to put the machine back as
it was between checks.

## What this step was checked against

Both builds, differing only in the switch:

- 76 of 76 screenshots the same over six scenarios, four of which start
  from a saved picture and so are the only ones that touch the cartridge's
  battery-backed RAM at all.
- The five sound scenarios unchanged.
- The program is 100464 bytes smaller, and of the 101 functions of the two
  coprocessors exactly one is left: the refusal.

## What the rest was checked against

Every replacement after the cartridge was held against the same two oracles,
and at the end the two builds differing in all five switches were compared
over sixteen scenarios chosen across the program -- the demo, the mode
changes, the boss fight, the animation paths, the music scroll, the stamp
effects, the fills, the text, the saved games: **312 of 312 screenshots the
same**, and the five sound scenarios unchanged throughout.
