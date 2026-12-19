# The sound driver

The music and the sound effects are not played by the cartridge. The game
uploads a program into the sound chip's own 64 KiB at boot and from then on
only sends it short commands through four bytes of letterbox. That program
is the sound driver, and it is the second piece of this game that has to
come across into C -- the first was the 65816 in the cartridge.

It is written for the SPC700, a processor of its own with its own memory,
and it is not in the ROM in any readable form: it has to be read out of the
chip's memory after boot (`SNESRECOMP_ARAM_DUMP` writes a dump).

## Where it sits

The driver occupies `$0500-$14xx` and `$1900-$27xx`. In the scenarios of
the tour it executes 1895 distinct instructions, plus 32 in the chip's own
boot ROM at `$FFC0`, which is not ours and does not need translating. Of the
49 addresses that are called as a routine, **all 49 are translated**.

That is not the same as the driver being translated, and counting call
targets turned out to be the wrong measure. `SNESRECOMP_SPC_LEFT` writes
every address the chip still runs itself, and over the five scenarios that
is **856 addresses of the driver and 42 million instructions**. The reason
is simple in hindsight: the driver's main loop is not *called* by anything,
so it never appeared in that count at all.

Where the work actually is:

| region | addresses | instructions | what it is |
|---|---|---|---|
| `$0500-$060F` | 119 | 39,875,811 | the main loop -- 95% of everything left |
| `$0E9F-$0FFF` | 156 | 1,949,928 | the upload handshake and what sits around it |
| `$2442-$2542` | 119 | 76,716 | |
| `$11FE-$1300` | 102 | 38,391 | |
| `$222E-$23FE` | 166 | 1,126 | |
| the rest | 194 | ~16,000 | |

(`$FFC0-$FFFB`, 32 more addresses, is the chip's own boot rom and is not
ours to translate.) The 36 addresses that are jumped to are
nearly all labels inside routines that are already done.

Echo and pitch modulation are provably never switched on, and noise only on
voice 7 -- which is why `src/dsp_native.c` can leave the echo unit out.

## How a routine comes across

Each routine is written into `ext/snesrecomp/src/spc_driver.c` and
registered at the bottom of that file. The chip then hands it its own
address and runs the C instead (`g_spcRecompHook` in LakeSnes' `spc.c`).
Three things decide whether it was done right, and none of them is
listening to it.

**The semantics come from the chip, not from a manual.** What each
instruction does to the registers and the flags is read off LakeSnes'
`spc.c` -- `spc_adc`, `spc_sbc`, `spc_cmp`, `MUL`, `MOVW` and the rest --
and mirrored. SBC and CMP work by adding the complement, so carry comes out
the way it does; stores read their destination before writing it; `POP`
leaves the flags alone and `MOV X,A` does not. The direct page is page 0 or
page 1 depending on the P flag, which `dp()` carries, and a direct-page
word wraps inside its page, which `read_dp16()` carries.

**A routine has to charge the chip the time its instructions cost.** Every
read, write and idle of the chip is one cycle, and the mixer runs off that
same clock: a routine that does its work in less time leaves the chip early
and the samples come out at other moments. The very first routine
translated here drifted exactly that way. The cost is measured rather than
looked up -- `SNESRECOMP_SPC_CYCLES` writes the real cost of every
instruction at every address -- and `spc_finish(n)` pays the difference at
the end. Where a routine has two paths, each path has its own number.

**Writes to the chip's registers go on the cycle the chip makes them.**
For plain RAM only the total counts, but `$00F2` and `$00F3` are the mixer
and it reads them on its own clock, so a write that lands a few cycles
early can fall on the other side of a sample. `spc_at(n)` holds the clock
until n cycles of the routine have passed, so the access that follows is
cycle n+1. A store reads its destination first, which is one cycle before
the write.

## The boundary rule

`apu_runCycles()` -- in `src/apu_native.c` -- runs **whole instructions** of the sound chip: the main
processor gets its turn only where one instruction ends and the next
begins. A translated routine counts as one instruction, however long it is.

For a routine that only touches RAM that costs nothing. For a routine that
talks to the other processor it is the difference between right and wrong.
`$063B` is the handshake: it reads the port at `$00F4+X` twice and only
believes the value when both reads agree, because the other processor can
write it in between. Translated as one routine of 56 cycles there is no "in
between" -- the two reads always agree and a check the driver was written
to perform can never fail. It changed the music from sample 512082 onward,
and `SNESRECOMP_APU_PORTS` showed why: one call that retried in the chip's
own run did not retry here and answered `$01` where the chip answered `$00`,
fourteen cycles early.

So where a routine talks to the other processor, its instruction boundaries
stay boundaries: it is registered in pieces, one per boundary that matters,
and each piece ends by handing the chip the next address.
`spc_func_register_part()` keeps the pieces together under the address the
routine starts at, so `SNESRECOMP_SPC_ONLY` still names one routine.

The same rule reaches one step further, through calls. `spc_call()` runs a
callee to completion inside one instruction of the chip, which is right for
a callee that only touches memory -- but `$0E9F`, the upload handshake,
spins on `$00F4` until the main processor puts `$CC` there. Called that way
it waits forever, because the wait and the writing that would end it are now
inside the same instruction. It hung the driver outright: the music scenario
ran until it had written 3.5 GB of samples.

For such a call, `spc_call_handover()` does what the CALL does and then
stops -- the two pushes, and the callee's address handed back to the chip,
which goes there as its next instruction. The address the callee returns to
then has to be a piece of its own, or left to the chip.

The ports are touched in only two places in the whole driver: `$063B`, which
is registered in six pieces, and `$0E9F`, which is reached by handover and
left to the chip. A third, the write at `$07D3`, sits in `$07CD` and will
need the same care.

## Where this stops: the main loop

The main loop is translated as far as `$0500` and `$0544`, and three more
pieces of it -- `$054A`, `$0568` and `$0577` -- are written and left
unregistered. Not because they are wrong. `$0568` is nine instructions with
no branches; it was traced against the chip at every arrival and leaves the
same registers, the same carry, zero and sign, the same stack pointer and
the same memory, and `SNESRECOMP_SPC_SPEND` measured it at exactly 29
cycles a call over 23579 calls -- the chip's own figure. Registering it
nonetheless moves the sound, by about 14 chip cycles.

The reason is not in the code, and it was measured rather than argued.
`apu_runCycles()` hands the two processors their turns between instructions
of the chip. Nine instructions translated into one routine is one turn
where the chip had nine. Cut the very same C into nine pieces of one
instruction each and the sound comes back bit for bit; leave it as one
routine and it does not.

So the boundary rule has a third face. It is not only a wait on the other
processor that needs the chip's own boundaries ($063B), and not only a call
to such a wait ($0E9F through $0764). In the loop that runs every tick,
where the handshake at $063B sits in the same round, the boundaries carry
the timing themselves.

What that leaves is a choice about the project rather than about these
three routines:

- leave the main loop to the chip, and keep `spc.c`;
- translate it and accept a shift of about 14 chip cycles -- a sub-sample
  offset, 0.36% on average, with the port traffic byte for byte the same
  and no note changed -- which means the sample stream is no longer the
  judge for this part;
- register it one instruction at a time, which is exact and removes the
  interpreter, and is also an interpreter written out by hand.

Until that is settled the three sit in `spc_driver.c`, translated, with the
measurement beside them.

## Checking a batch

1. `ext/snesrecomp/tools/disasm_spc700.py` reads the routine out of the
   memory dump. `--verify` walks it from every address the chip really
   executed and catches a wrong instruction length at once.
2. The cost of each instruction comes from `SNESRECOMP_SPC_CYCLES`. Mind
   that this is one measuring run: an address missing from it was not
   executed *then*, which is not the same as never. `$0764` was marked that
   way and the chip arrives there three times in the music scenario.
3. `tools/audio_capture.py <scenario> <out.raw>` records the samples the
   chip makes during one scenario, and `tools/audio_check.py` holds that
   recording against the one from before.
4. When something differs, `SNESRECOMP_SPC_ONLY=<addresses>` registers only
   part of the batch, which halves the suspects per run.

The five scenarios used as the oracle are `music`, `letters`, `gnat`,
`title` and `animation`.

Identical sound only proves something about code that ran, so
`SNESRECOMP_SPC_FUNCS` is read along with it: it counts every translated
routine over a run. Of the 69 registered entry points, nearly all are reached by at
least one of the five scenarios, several hundreds of thousands of times.
The exception is `$0933`, which is only ever called from a path that none
of them take -- its code does run, but as part of `$0931`, which walks into
it, so the entry point itself stays untouched. Beyond that, four routines
have a side that no scenario takes: `$1395`, `$23CB` and `$13C6` each have
a cold branch, `$0B42` is never reached past its second branch, and the
same holds for one branch each in `$093E`, `$0AEA` and `$0B85`. Those are
translated from the code and say so where they stand.

`audio_check.py` separates two things that look alike. Sound that drifts
differs from some sample onward. Two runs can also be identical over every
sample they share and still differ by one in length: a translated routine
pays its padding at the end of the routine rather than spread through it,
so the clock can be a few cycles out *within* a routine while the total
over a run matches exactly, and a run cut off at a fixed frame can then
hold one more sample in its last drain. `animation` shows that and nothing
else.

## Diagnostics

| Variable | What it writes |
|---|---|
| `SNESRECOMP_ARAM_DUMP` | the sound chip's 64 KiB, to read the driver out of |
| `SNESRECOMP_SPC_MAP` | every address the chip executed |
| `SNESRECOMP_SPC_CYCLES` | what each instruction cost, per address |
| `SNESRECOMP_SPC_FUNCS` | how often each translated routine ran, and the chip's clock |
| `SNESRECOMP_SPC_ONLY` | register only these routines |
| `SNESRECOMP_SPC_WHEN` | `<pc>:<file>` -- the clock and registers at one address, translated or not |
| `SNESRECOMP_APU_PORTS` | every answer the chip puts on a port, with the clock beside it |
| `SNESRECOMP_SPC_LEFT` | every address the chip still runs itself, and how often |
| `SNESRECOMP_SPC_SPEND` | how many cycles each translated routine has spent in all |
| `SNESRECOMP_AUDIO_DUMP` | the samples themselves |
