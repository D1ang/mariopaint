"""Record what the sound chip makes during one scenario.

  py tools/audio_capture.py <scenario> <out.raw> [KEY=VALUE ...]

The build to run comes from MP_EXE, the scenario from canvas_tour's own
list, and the samples land in <out.raw> through SNESRECOMP_AUDIO_DUMP.
Extra KEY=VALUE arguments go into the run's environment, which is how a
single routine is switched on or off with SNESRECOMP_SPC_ONLY while
bisecting.

This is one half of the judge for a translated driver routine; the other
is tools/audio_check.py, which compares two of these recordings.
"""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import canvas_tour as ct

ROM = os.environ.get("MP_ROM", "/home/claude/rom/Mario Paint (Europe).sfc")


def capture(scenario, out, extra=None):
    out = os.path.abspath(out)
    env = {"SNESRECOMP_AUDIO_DUMP": out}
    env.update(extra or {})
    work = tempfile.mkdtemp(prefix="audio_")
    try:
        ct.run(ROM, ct.SCENARIOS[scenario], work, extra_env=env)
    finally:
        shutil.rmtree(work, ignore_errors=True)   # the screens are not the point here
    return os.path.getsize(out) // 4


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    scenario, out = sys.argv[1], sys.argv[2]
    extra = dict(a.split("=", 1) for a in sys.argv[3:])
    print(f"{scenario}: {capture(scenario, out, extra)} samples -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
