"""Launch a local test program with real stdin, stdout and argv on each desktop."""
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

EXE = ".exe" if os.name == "nt" else ""


def copy_package(root, work):
    """Build isolated doubles from the same locked dependencies as the editor.

    Project-local packages can still be present after the global cache is
    pruned. Copy only the source trees, never a compiler store or build output.
    """
    for part in ("package.blood", "package.lock"):
        shutil.copyfile(root / part, work / part)
    deps = Path(".blood") / "pkgs"
    if (root / deps).is_dir():
        shutil.copytree(root / deps, work / deps, symlinks=True)


def stand_in(work, name, script, *args):
    path = work / (name + "-double" + EXE)
    command = [sys.executable, "-X", "utf8", str(Path(script).resolve()), *map(str, args)]
    if os.name == "nt":
        prefix = json.dumps(subprocess.list2cmdline(command))
        subprocess.run(["clang", f"-DDOUBLE_COMMAND=L{prefix}", Path(__file__).with_name("film_double.c"),
                        "-o", path], check=True)
    else:
        path.write_text("#!/bin/sh\nexec " + shlex.join(command) + ' "$@"\n')
        path.chmod(0o700)
    return path


def clean_env():
    names = ("HOME", "PATH", "TMPDIR", "BLOOD_HOME", "BLOOD_TOOLCHAIN", "BLOOD_CC", "CRIMSON_CLANG", "DEVELOPER_DIR",
             "BLOOD_PKG_CACHE", "BLOOD_STD_STORE",
             "USERPROFILE", "LOCALAPPDATA", "APPDATA", "SYSTEMROOT", "TEMP", "TMP", "PROGRAMFILES", "PROGRAMFILES(X86)",
             "COMSPEC", "PATHEXT", "WINDIR", "SYSTEMDRIVE", "PROGRAMW6432", "INCLUDE", "LIB", "LIBPATH", "VCTOOLSINSTALLDIR",
             "WINDOWSSDKDIR", "WINDOWSSDKVERSION")
    return {k: os.environ[k] for k in names if k in os.environ}


def isolated_home(home):
    env = {"HOME": str(home), "CRIMSON_HOME": str(home), "PATH": "/usr/bin:/bin"}
    if os.name == "nt":
        env.update(USERPROFILE=str(home), LOCALAPPDATA=str(home), APPDATA=str(home), TEMP=str(home), TMP=str(home),
                   SYSTEMROOT=os.environ["SYSTEMROOT"], PATH=os.path.join(os.environ["SYSTEMROOT"], "System32"))
    return env


def install_claude(home):
    """The test home is private. No model or real terminal is involved."""
    stub = stand_in(home, "claude", __file__, "--opened", home / "agent.json")
    stub.rename(home / ("claude" + EXE))
    if os.name != "nt":
        terminal = home / "kitty"
        terminal.write_text('#!/bin/sh\nexec "$@"\n')
        terminal.chmod(0o700)


if __name__ == "__main__":
    if sys.argv[1] == "--install":
        install_claude(Path(sys.argv[2]).resolve())
    elif sys.argv[1] == "--opened":
        if sys.argv[3:] == ["--version"]:
            print("2.0 (stand-in)")
        else:
            flags = dict(zip(sys.argv[3::2], sys.argv[4::2], strict=True))
            config = json.loads(Path(flags["--mcp-config"]).read_text(encoding="utf-8"))
            args = config["mcpServers"]["crimson"]["args"]
            assert args[:2] == ["mcp", "--workspace"] and Path(args[2]).resolve() == Path.cwd()
            assert "clip_id" in flags["--append-system-prompt"] and "crimson" in flags["--allowedTools"]
            Path(sys.argv[2]).write_text(json.dumps(flags["--name"]), encoding="utf-8")
