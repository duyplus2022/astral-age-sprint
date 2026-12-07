#!/usr/bin/env python3
"""Astral Age Sprint entry program (program/v1).

Copies the pre-made keyframes sheet (keyframes.jpg, sitting next to this
file) to <MAKEFUN_OUTPUT_DIR>/entry.png and prints that path.
Standard library only.
"""

import os
import shutil
import sys


def main() -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    src = os.path.join(here, "keyframes.jpg")
    if not os.path.isfile(src):
        print(f"error: keyframes.jpg not found next to main.py (looked in {here})",
              file=sys.stderr)
        return 1

    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    dest = os.path.join(out_dir, "entry.png")

    shutil.copyfile(src, dest)

    # Verify the copy landed whole: sizes must match, else copy once more
    # and raise if it still does not.
    src_size = os.path.getsize(src)
    if os.path.getsize(dest) != src_size:
        shutil.copyfile(src, dest)
        if os.path.getsize(dest) != src_size:
            print(f"error: copied entry.png is {os.path.getsize(dest)} bytes, "
                  f"expected {src_size}", file=sys.stderr)
            return 1

    print(dest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
