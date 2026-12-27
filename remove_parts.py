#!/usr/bin/env python3

# Remove Parts

# This script makes a copy of a USDZ file without the parts you name, such as a studio floor or camera.
# Images that nothing uses anymore are left out too. Everything else stays the same.

# To run:
# - .venv/bin/python remove_parts.py original.usdz clean.usdz /root/scenario /root/env_light

import argparse
import os
import sys
import tempfile
import zipfile

from pxr import Sdf


def find_images(layer):
    """List every file the scene points to."""
    found = set()

    def visit(path):
        spec = layer.GetObjectAtPath(path)
        if isinstance(spec, Sdf.AttributeSpec) and isinstance(spec.default, Sdf.AssetPath):
            found.add(os.path.normpath(spec.default.path))

    layer.Traverse(Sdf.Path.absoluteRootPath, visit)
    return found


def main():
    parser = argparse.ArgumentParser(description="Copy a USDZ file without some of its parts.")
    parser.add_argument("source")
    parser.add_argument("output")
    parser.add_argument("parts", nargs="+", help="paths of the parts to remove")
    args = parser.parse_args()

    if os.path.exists(args.output):
        sys.exit(f"Already exists: {args.output}")

    with tempfile.TemporaryDirectory() as folder:
        with zipfile.ZipFile(args.source) as package:
            names = [i.filename for i in package.infolist() if not i.is_dir()]
            package.extractall(folder)

        # The scene always comes first in a USDZ.
        layer = Sdf.Layer.FindOrOpen(os.path.join(folder, names[0]))
        before = find_images(layer)
        for part in args.parts:
            prim = layer.GetPrimAtPath(part)
            if not prim:
                sys.exit(f"Not in this file: {part}")
            del prim.nameParent.nameChildren[prim.name]
        unused = before - find_images(layer)

        scene = os.path.join(folder, "clean_scene.usdc")
        layer.Export(scene)
        writer = Sdf.ZipFileWriter.CreateNew(args.output)
        writer.AddFile(scene, names[0])
        for name in names[1:]:
            if os.path.normpath(name) not in unused:
                writer.AddFile(os.path.join(folder, name), name)
        if not writer.Save():
            sys.exit(f"Could not write {args.output}")
    print(f"Removed {len(args.parts)} parts and {len(unused)} images: {sorted(unused)}")


if __name__ == "__main__":
    main()
