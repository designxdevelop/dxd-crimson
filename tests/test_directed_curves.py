"""Check Blender's native linked curve data, animation and font mounting."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

BLENDER = shutil.which("blender") or "/opt/homebrew/bin/blender"


def inspect_curves(path):
    import bpy
    from mathutils import Vector

    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bridges" / "blender"))
    from directed_scene import build
    from render_scene import Rig

    row = {"count": 3, "offset": [1, 0, 0]}
    cfg = {"frames": 5, "scene": {
        "version": 1,
        "camera": {"position": [0, -6, 2], "target": [1, 0, 1]},
        "materials": [{"id": "red", "color": "#ff0000"}, {"id": "blue", "color": "#0000ff"}],
        "objects": [
            {"id": "car", "type": "group", "keys": [{"t": 1, "position": [2, 0, 0]}]},
            {"id": "arcs", "type": "tube", "parent": "car", "material": "red", "repeat": row,
             "points": [[0, 0, 0], [0.5, 0, -0.1], [1, 0, 0]], "radii": [1, 0.4, 1],
             "keys": [{"t": 1, "position": [0, 0, 1]}]},
            {"id": "other", "type": "instance", "source": "arcs", "material": "blue", "position": [0, 1, 0]},
            {"id": "radial", "type": "instance", "source": "letters", "position": [1, 0, 0],
             "material": "blue", "repeat": {"count": 2, "turn": [0, 0, 90], "around": [0, 0, 0]}},
            {"id": "letters", "type": "text", "body": "R", "material": "red", "repeat": row},
        ],
    }}
    build(Rig(cfg), cfg)
    bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
    bpy.ops.wm.open_mainfile(filepath=path, load_ui=False, use_scripts=False)
    s = bpy.context.scene
    objects = s.objects
    for prefix, sibling, kind in (("arcs", "other", "CURVE"), ("letters", "radial", "FONT")):
        source = objects[prefix]
        assert source.type == kind and source.data == objects[sibling].data
        assert source.active_material.name == "red" and objects[sibling].active_material.name == "blue"
        for n, x in enumerate((prefix, prefix + ".001", prefix + ".002")):
            assert objects[x].data == source.data
            assert abs(objects[x].delta_location.x - n) < 1e-5
    assert abs(objects["arcs"].data.splines[0].bezier_points[1].radius - 0.4) < 1e-5
    for frame, dx, z in ((1, 0, 0), (5, 2, 1)):
        s.frame_set(frame)
        for i, key in enumerate(("arcs", "arcs.001", "arcs.002")):
            assert objects[key].parent == objects["car"]
            assert (objects[key].matrix_world.translation - Vector((dx + i, 0, z))).length < 1e-5
    for name in ("letters", "letters.001", "letters.002", "radial", "radial.001"):
        ob = objects[name]
        normal = ob.matrix_world.to_3x3() @ Vector((0, 0, 1))
        expected = (1, 0, 0) if name == "radial.001" else (0, -1, 0)
        assert (normal - Vector(expected)).length < 1e-5, (name, normal)
    assert (objects["radial.001"].matrix_world.translation - Vector((0, 1, 0))).length < 1e-5


class DirectedCurves(unittest.TestCase):
    @unittest.skipUnless(os.access(BLENDER, os.X_OK), "needs Blender 5.1+")
    def test_linked_curves_survive_reopening(self):
        with tempfile.TemporaryDirectory(prefix="crimson-curves-") as tmp:
            run = subprocess.run([BLENDER, "-b", "-t", "3", "--factory-startup", "--disable-autoexec",
                                  "--python-exit-code", "1", "--python", str(Path(__file__).resolve()),
                                  "--", "--inspect-curves", str(Path(tmp) / "curves.blend")],
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stdout[-1800:] + run.stderr[-1000:])


if __name__ == "__main__":
    if "--inspect-curves" in sys.argv:
        inspect_curves(sys.argv[-1])
    else:
        unittest.main()
