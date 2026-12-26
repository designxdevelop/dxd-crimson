"""Exercise the CI selection rules without GitHub access."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import plan


class Planning(unittest.TestCase):
    def test_independent_changes(self):
        self.assertEqual(plan.affected(["src/desktop.blood", "src/update.blood"]), "app")
        self.assertEqual(plan.affected(["ci/player/play.c", "tests/test_curves.c"]), "player")

    def test_version_bumps_and_toolchain_changes(self):
        paths = ["src/edit.blood", "docs/editing.md", "macos/Info.plist", "package.blood"]
        old = b'    version: "1.0.3"\n    toolchain: "0.0.21"'
        new = old.replace(b"1.0.3", b"1.0.4")
        with patch.object(plan.subprocess, "check_output", side_effect=[old, new]):
            self.assertEqual(plan.affected(paths), "app")
        with patch.object(plan.subprocess, "check_output", side_effect=[old, new.replace(b"21", b"22")]):
            self.assertEqual(plan.affected(paths), "all")

    def test_shared_unknown_empty_and_renames(self):
        for path in ["assets/looks/world.png", "native/port/sys.c", "package.lock", "tests/test_films.py",
                     ".github/workflows/build.yml", "src/new.c", "unknown", "ci/plan.py"]:
            self.assertEqual(plan.affected([path]), "all")
        self.assertEqual(plan.affected([]), "all")
        self.assertEqual(plan.affected(["ci/player/play.c", "src/file.blood"]), "all")

    def test_missing_or_unavailable_evidence_runs_everything(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "output"
            for event, ref in [("push", "refs/heads/main"), ("push", "refs/tags/test-build"),
                               ("workflow_dispatch", "refs/heads/main"), ("pull_request", "refs/pull/21/merge")]:
                env = dict(GITHUB_EVENT_NAME=event, GITHUB_REF=ref, GITHUB_OUTPUT=str(output),
                           GITHUB_REPOSITORY="owner/app", GITHUB_SHA="merge")
                output.write_text("")
                with patch.dict(os.environ, env), patch.object(plan, "api", side_effect=OSError) as api, \
                        patch.object(plan.subprocess, "check_output", side_effect=["abc", OSError()]):
                    plan.main()
                    self.assertEqual(output.read_text(), "scope=all\ntree=abc\n")
                    self.assertEqual(api.called, event == "push" and ref == "refs/heads/main")

    def setUp(self):
        self.pr = dict(merged_at="today", merge_commit_sha="merge", number=21,
                       base=dict(ref="main"), head=dict(repo=dict(full_name="owner/app"), sha="head"))
        self.run = dict(id=42, head_repository=dict(full_name="owner/app"), head_sha="head",
                        event="pull_request", conclusion="success", pull_requests=[])
        self.step = dict(name="Verified PR 21 tree abc", conclusion="success")
        self.job = dict(name="linux-checks", conclusion="success", steps=[self.step])

    def verify(self):
        with patch.object(plan, "api", side_effect=[[self.pr], dict(workflow_runs=[self.run]),
                                                   dict(jobs=[self.job])]):
            return plan.verified_run("owner/app", "merge", "abc")

    def test_only_same_repository_and_exact_green_tree(self):
        self.assertEqual(self.verify(), 42)
        for obj, field, value in [
            (self.pr, "merged_at", None), (self.pr, "merge_commit_sha", "other"),
            (self.pr["head"]["repo"], "full_name", "fork/app"),
            (self.run, "conclusion", "failure"), (self.run, "event", "push"),
            (self.pr, "number", 22), (self.run, "head_sha", "other"),
            (self.job, "conclusion", "cancelled"), (self.step, "name", "Verified PR 21 tree def"),
            (self.step, "conclusion", "skipped"),
        ]:
            with self.subTest(field=field), patch.dict(obj, {field: value}):
                self.assertIsNone(self.verify())


if __name__ == "__main__":
    unittest.main()
