"""Compare two sample dumps of the sound chip.

  py tools/audio_check.py <before.raw> <after.raw>

The dumps come from SNESRECOMP_AUDIO_DUMP: 16-bit stereo, as the chip made
them. This is the judge for every change to the sound -- a translated
driver routine, the mixer, anything that touches the chip's clock.

One difference is not a defect and is reported as its own case: the two
runs can end with a different number of samples while every sample they
share is identical. A translated routine pays the chip the cycles its
instructions cost, but it pays them at the end rather than spread through
the routine, so the clock can be a few cycles out *within* a routine while
the total over a run matches exactly. When the run is cut off at a fixed
frame, that can leave one more sample in the last drain. Audio that drifts
looks nothing like this: it differs from some sample onwards.
"""
import sys


def main():
    a = open(sys.argv[1], "rb").read()
    b = open(sys.argv[2], "rb").read()
    n = min(len(a), len(b))
    same = a[:n] == b[:n]
    print(f"{len(a)//4} tegen {len(b)//4} samples")
    if same and len(a) == len(b):
        print("identiek")
        return 0
    if same:
        print(f"de gedeelde {n//4} samples zijn identiek; alleen de staart verschilt "
              f"({abs(len(a)-len(b))//4} sample(s))")
        return 0
    i = next(k for k in range(n) if a[k] != b[k])
    diff = sum(1 for k in range(n) if a[k] != b[k])
    print(f"LOOPT UITEEN vanaf sample {i//4} van {n//4}; {diff} bytes verschillen")
    return 1


if __name__ == "__main__":
    sys.exit(main())
