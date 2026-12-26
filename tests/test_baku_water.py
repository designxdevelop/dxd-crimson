"""Compare Baku's contact mask with an unbounded nearest-face evaluation."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import uuid

if __package__:
    from . import test_directed_baku as baku
else:
    import test_directed_baku as baku


@unittest.skipUnless(os.access(baku.BA, os.X_OK), "needs the local Baku renderer")
class WaterContact(unittest.TestCase):
    build = baku.DirectedBaku.build
    probe = baku.DirectedBaku.probe

    def setUp(self):
        self.session = "crimson-water-" + uuid.uuid4().hex[:12]
        folder = tempfile.TemporaryDirectory(prefix="crimson-water-")
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name).resolve()
        self.addCleanup(self.ba, "session.shutdown")
        for file in baku.BRIDGE.glob("*.js"):
            shutil.copyfile(file, self.dir / file.name)

    def ba(self, *args, error=False):
        run = subprocess.run([baku.BA, "--session", self.session, *args], env={**os.environ, "BAKU_GPU": "0"},
                             text=True, capture_output=True, timeout=180)
        self.assertEqual(run.returncode != 0, error, run.stdout[-2000:] + run.stderr[-2000:])
        return json.loads(run.stderr if error else run.stdout)

    def test_contact_matches_all_faces_through_a_moving_obstacle(self):
        # The moving rock travels outside its starting bounds. The clock
        # can stop while a newly arrived rock still has to lift the water.
        rock = {"id": "edge", "type": "stone", "form": "block", "step": 0.12, "size": [1.6, 1.6, 1.2],
                "position": [-4, -2, 0], "keys": [{"t": 1, "position": [4, -2, 0], "rotation": [0, 0, 47]}]}
        for speed, swell in ((0, 0.18), (1.8, 0.86)):
            with self.subTest(speed=speed, swell=swell):
                sea = {"turn": 35, "foam": 0.4, "swell": swell, "along": 8, "speed": speed}
                self.build({"version": 1, "camera": baku.CAMERA, "seed": 5, "environment": {"sea": sea},
                            "objects": [rock]}, elapsed_ms=900, review=0)
                timed, masks, differences, contacts = self.probe("""
                    const sea = s.objects.get('Sea');
                    const tree = sea.modifiers.get('Waves').node_group;
                    const graph = bpy.context.evaluated_depsgraph_get();
                    const frames = [1, 3, 5, 7, 9];
                    function sample(frame) {
                      s.frame_set(frame);
                      const d = sea.evaluated_get(graph).data;
                      const n = d.vertices.length, all = new Float32Array(5 * n);
                      d.vertices.foreach_get('co', all.subarray(0, 3 * n));
                      d.attributes.get('Contact').data.foreach_get('value', all.subarray(3 * n, 4 * n));
                      d.attributes.get('foam').data.foreach_get('value', all.subarray(4 * n));
                      return all;
                    }
                    const masked = frames.map(sample);
                    let masks = 0, timed = false;
                    for (const node of tree.nodes) {
                      if (node.bl_idname === 'GeometryNodeInputSceneTime') timed = true;
                      if (node.bl_idname !== 'GeometryNodeStoreNamedAttribute' &&
                          node.bl_idname !== 'GeometryNodeSetPosition') continue;
                      const input = node.inputs.get('Selection');
                      if (!input.is_linked) continue;
                      tree.links.remove(input.links[0]);
                      input.default_value = true;
                      masks++;
                    }
                    let differences = 0;
                    const contacts = frames.map((frame, index) => {
                      const reference = sample(frame), arr = masked[index];
                      for (let i = 0; i < arr.length; i++) if (reference[i] !== arr[i]) differences++;
                      const n = arr.length / 5;
                      let weight = 0, centre = 0;
                      for (let i = 0; i < n; i++) {
                        const touch = arr[3 * n + i];
                        weight += touch;
                        centre += touch * arr[3 * i];
                      }
                      return [weight, centre / weight];
                    });
                    return [timed, masks, differences, contacts];
                """)
                self.assertEqual(timed, speed != 0)
                self.assertEqual(masks, 2)
                self.assertEqual(differences, 0)
                self.assertTrue(all(weight > 1 for weight, _ in contacts))
                self.assertLess(contacts[0][1], -3)
                self.assertGreater(contacts[-1][1], 3)


if __name__ == "__main__":
    unittest.main()
