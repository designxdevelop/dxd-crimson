"""The cloud path is the default unless the worker actually passed."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import release


@patch("release.platform.machine", return_value="arm64")
@patch("release.platform.system", return_value="Darwin")
@patch("release.shutil.which", return_value="/bin/tool")
class Routing(unittest.TestCase):
    def test_offline(self, *_):
        with patch("release.sp.run", side_effect=FileNotFoundError):
            self.assertEqual(release.routes(False), ["mac"])
        with patch("release.sp.run", side_effect=subprocess.TimeoutExpired("ssh", 15)):
            self.assertEqual(release.routes(False), ["mac"])

    def test_online_and_forced_cloud(self, *_):
        with patch("release.available", return_value=True) as probe:
            self.assertEqual(release.routes(True), [])
            probe.assert_not_called()
            self.assertEqual(release.routes(False), ["mac", "linux"])
            with patch("release.shutil.which", return_value=None):
                self.assertEqual(release.routes(False), ["linux"])

    def test_mid_build_disconnect_and_failure(self, *_):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "src"
            (root / "ci").mkdir(parents=True)
            (root / "ci/local-linux.sh").touch()
            (root.parent / "linux-input.tar").touch()
            with patch("release.sp.run", side_effect=subprocess.CalledProcessError(75, "mac")):
                self.assertIsNone(release.run_local("mac", root))
            for code in (75, 255):
                with patch("release.sp.run", side_effect=subprocess.CalledProcessError(code, "ssh")):
                    self.assertIsNone(release.run_local("linux", root))
            for machine in ("mac", "linux"):
                with patch("release.sp.run", side_effect=subprocess.CalledProcessError(1, "test")):
                    with self.assertRaises(subprocess.CalledProcessError):
                        release.run_local(machine, root)
                with patch("release.sp.run", side_effect=subprocess.TimeoutExpired("job", 60)):
                    self.assertIsNone(release.run_local(machine, root))
                with patch("release.sp.run"):
                    self.assertEqual(release.run_local(machine, root), machine)


if __name__ == "__main__":
    unittest.main()
