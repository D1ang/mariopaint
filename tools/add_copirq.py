"""Put the COP vector and the IRQ handler into mp_boot.c.

  py tools/add_copirq.py

Kept as a script rather than typed in by hand because this translation was
once blamed for a difference between the two builds, wrongly: the binaries
that "proved" it guilty turned out not to contain the registrations at all.
With the change as a script the source state of a measurement is exact.
"""
import os, sys

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "recomp", "mp_boot.c")

BODIES = '''/* ========================================================================
 * $00:80AE - COP vector
 *
 * The game never uses COP, so the vector holds a bare RTI.
 * ======================================================================== */
void mp_0080AE(void) {
}

/* ========================================================================
 * $00:80AF - IRQ handler
 *
 * Saves the registers, puts the direct page at 0 and the data bank at the
 * program bank, then reads $4211 (TIMEUP), which is what acknowledges the
 * interrupt. With bit 7 set the IRQ is ours and the handler the game left
 * in $00:017E runs (JML [$017E], a 24-bit pointer); it returns to $80CB
 * and falls into the restore. With no handler the read is all that
 * happens. The game leaves $017E empty, so the body below never runs; the
 * vector is translated because the hardware can still take it.
 * ======================================================================== */
void mp_0080AF(void) {
    uint8_t saved_db = g_cpu.DB;
    uint16_t saved_dp = g_cpu.DP;
    g_cpu.DP = 0x0000;              /* PEA $0000; PLD */
    g_cpu.DB = 0x00;                /* PHK; PLB      */
    uint8_t timeup = bus_read8(0x00, 0x4211);
    if (timeup & 0x80) {
        uint32_t handler = (uint32_t)bus_wram_read16(0x017E)
                         | ((uint32_t)bus_wram_read8(0x0180) << 16);
        func_table_call(handler);
    }
    g_cpu.DB = saved_db;            /* PLD; PLB at the end of the handler */
    g_cpu.DP = saved_dp;
    op_rep(0x30);                   /* REP #$30 before the pulls */
}

'''


def main():
    s = open(P).read()
    if "mp_0080AE" in s:
        print("zit er al in")
        return 0
    i = s.index("void mp_0080D4(void) {")
    s = s[:i] + BODIES + s[i:]
    s = s.replace("void mp_0080D4(void);  /* NMI handler */",
                  "void mp_0080AE(void);  /* COP vector */\n"
                  "void mp_0080AF(void);  /* IRQ handler */\n"
                  "void mp_0080D4(void);  /* NMI handler */")
    s = s.replace("    func_table_register(0x0080D4, mp_0080D4);",
                  "    func_table_register(0x0080AE, mp_0080AE);\n"
                  "    func_table_register(0x0080AF, mp_0080AF);\n"
                  "    func_table_register(0x0080D4, mp_0080D4);")
    open(P, "w").write(s)
    print("COP ($00:80AE) en IRQ ($00:80AF) toegevoegd en geregistreerd")
    return 0


if __name__ == "__main__":
    sys.exit(main())
