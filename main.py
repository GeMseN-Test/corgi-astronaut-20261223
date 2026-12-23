#!/usr/bin/env python3
"""Corgi Astronaut Slurping Ramen in Zero Gravity — Muse Image picture.

The final picture was generated with Muse Image and approved by the
owner: a cheerful corgi in a tiny astronaut spacesuit floats in zero
gravity beside a round station window over Earth, slurping instant
ramen with chopsticks while a narutomaki fish cake sits on its nose
and loose lunch drifts away weightless.

This program writes that exact approved picture to
$MAKEFUN_OUTPUT_DIR/entry.png (default /output/entry.png). The image
bytes are a 1024x1024 JPEG (the gate accepts a whole PNG or JPEG of
at most 1 MiB at 1024x1024; a lossless PNG of this picture is over
1 MiB, so the approved picture is stored as high-quality JPEG).
Standard library only, no network.
"""

import os
import shutil


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    src = os.path.join(here, "entry.jpg")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    dst = os.path.join(out_dir, "entry.png")
    shutil.copyfile(src, dst)
    os.chmod(dst, 0o644)
    print("wrote", dst)


if __name__ == "__main__":
    main()
