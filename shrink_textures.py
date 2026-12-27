#!/usr/bin/env python3

# Shrink Textures

# This script makes a copy of a USDZ file with smaller textures.
# Only images larger than the limit change. The models, materials and smaller images stay exactly the same.
# 16-bit PNG files stay 16-bit, so image size is the only difference between the two files.
# EXR images and USDZ files packed inside the USDZ are not changed.

# To set up:
# - python3 -m venv .venv
# - .venv/bin/pip install -r requirements.txt

# To run:
# - .venv/bin/python shrink_textures.py original.usdz smaller.usdz --max 2048

import argparse
import os
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor

import cv2
from PIL import Image
from pxr import Sdf

Image.MAX_IMAGE_PIXELS = None
WORKERS = 6


def shrink(path, limit):
    """Shrink one image in place. Return its old and new size, or None if it already fits."""
    with Image.open(path) as image:
        old = image.size
        if max(old) <= limit:
            return None
        scale = limit / max(old)
        new = tuple(max(1, round(side * scale)) for side in old)
        if image.format == "JPEG":
            small = image.resize(new, Image.LANCZOS)
            small.save(path, "JPEG", quality=95, subsampling=0, icc_profile=image.info.get("icc_profile"))
            return old, new
    # Pillow turns 16-bit color PNGs into 8-bit, so OpenCV handles PNG files.
    pixels = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    small = cv2.resize(pixels, new, interpolation=cv2.INTER_AREA)
    if small.dtype != pixels.dtype or not cv2.imwrite(path, small):
        raise RuntimeError(f"Could not shrink {path}")
    return old, new


def main():
    parser = argparse.ArgumentParser(description="Copy a USDZ file with smaller textures.")
    parser.add_argument("source")
    parser.add_argument("output")
    parser.add_argument("--max", type=int, default=2048, help="longest side allowed, in pixels")
    args = parser.parse_args()

    if os.path.exists(args.output):
        sys.exit(f"Already exists: {args.output}")

    with tempfile.TemporaryDirectory() as folder:
        with zipfile.ZipFile(args.source) as package:
            names = [i.filename for i in package.infolist() if not i.is_dir()]
            package.extractall(folder)

        images = [n for n in names if n.lower().endswith((".png", ".jpg", ".jpeg"))]
        with ThreadPoolExecutor(WORKERS) as pool:
            results = list(pool.map(lambda n: shrink(os.path.join(folder, n), args.max), images))

        # USDZ needs its files in the same order and lined up a certain way. This writer handles that.
        writer = Sdf.ZipFileWriter.CreateNew(args.output)
        for name in names:
            writer.AddFile(os.path.join(folder, name), name)
        if not writer.Save():
            sys.exit(f"Could not write {args.output}")

    for name, result in zip(images, results):
        if result:
            print(f"{name}: {result[0][0]}x{result[0][1]} -> {result[1][0]}x{result[1][1]}")
    print(f"\nShrunk {sum(1 for r in results if r)} of {len(images)} images.")


if __name__ == "__main__":
    main()
