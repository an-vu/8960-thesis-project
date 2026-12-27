#!/usr/bin/env python3

# Reduce Triangles

# This Blender script makes a copy of a model with fewer triangles and saves it as a USDZ file.
# Every mesh is cut by the same ratio. Meshes with fewer than 2,000 triangles are left alone, and no mesh is cut below that.
# The textures are copied from the original USDZ file, so triangle count is the only planned difference.
# The Blender file itself is never saved or changed.

# To run:
# - blender -b model.blend --python-exit-code 1 --python reduce_triangles.py -- original.usdz lighter.usdz 1500000

import os
import sys
import tempfile
import zipfile

import bpy
from pxr import Sdf

SMALL_MESH = 2000


def count_triangles(objects):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    counts = {}
    for obj in objects:
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        mesh.calc_loop_triangles()
        counts[obj] = len(mesh.loop_triangles)
        evaluated.to_mesh_clear()
    return counts


def find_ratio(counts, target):
    """Find the one ratio that brings the whole model down to the target."""
    low, high = 0.0, 1.0
    for _ in range(50):
        ratio = (low + high) / 2
        total = sum(n if n <= SMALL_MESH else max(n * ratio, SMALL_MESH) for n in counts.values())
        low, high = (ratio, high) if total < target else (low, ratio)
    return ratio


def main():
    original, output, target = sys.argv[sys.argv.index("--") + 1:]
    target = int(target)
    if os.path.exists(output):
        sys.exit(f"Already exists: {output}")

    meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    counts = count_triangles(meshes)
    before = sum(counts.values())
    if target >= before:
        sys.exit(f"The model already has only {before:,} triangles.")

    ratio = find_ratio(counts, target)
    for obj, triangles in counts.items():
        if triangles > SMALL_MESH:
            modifier = obj.modifiers.new("Reduce", "DECIMATE")
            modifier.ratio = max(ratio, SMALL_MESH / triangles)
    after = sum(count_triangles(meshes).values())
    print(f"RESULT {before:,} -> {after:,} triangles, ratio {ratio:.4f}")

    with tempfile.TemporaryDirectory() as folder, zipfile.ZipFile(original) as package:
        names = [i.filename for i in package.infolist() if not i.is_dir()]
        package.extractall(folder)
        # The scene comes first in a USDZ. Write the new one, then reuse the original images.
        scene = os.path.join(folder, "new_scene.usdc")
        bpy.ops.wm.usd_export(filepath=scene, export_textures_mode="KEEP", relative_paths=False)

        layer = Sdf.Layer.FindOrOpen(scene)
        images = {os.path.basename(n): n for n in names[1:]}
        missing = []

        def fix_paths(path):
            spec = layer.GetObjectAtPath(path)
            if isinstance(spec, Sdf.AttributeSpec) and isinstance(spec.default, Sdf.AssetPath) and spec.default.path:
                name = os.path.basename(spec.default.path)
                if name in images:
                    spec.default = Sdf.AssetPath("./" + images[name])
                else:
                    missing.append(name)

        layer.Traverse(Sdf.Path.absoluteRootPath, fix_paths)
        if missing:
            sys.exit(f"These images are not in the original USDZ: {sorted(set(missing))}")
        layer.Save()

        writer = Sdf.ZipFileWriter.CreateNew(output)
        writer.AddFile(scene, os.path.splitext(os.path.basename(output))[0] + ".usdc")
        for name in names[1:]:
            writer.AddFile(os.path.join(folder, name), name)
        if not writer.Save():
            sys.exit(f"Could not write {output}")
    print(f"RESULT saved {output}")


main()
