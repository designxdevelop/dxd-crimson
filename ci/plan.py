"""Select independent Linux checks. Missing evidence always means more tests."""
import json
import os
import re
from pathlib import Path
import subprocess

import package_inputs

ROOT = Path(__file__).resolve().parents[1]

# These are inputs only to the standalone player job, never to the packaged app.
PLAYER_ONLY = {
    "ci/player/make.py", "ci/player/play.c", "ci/player/run.sh",
    "tests/test_curves.c", "tests/blood_harness_stub.c", "tests/test_decoding.c", "tests/test_decoding.sh",
}


def version_only():
    # Package edits can change the toolchain. Allow only a simple version bump.
    def manifest(rev):
        return subprocess.check_output(["git", "show", f"{rev}:package.blood"])

    version = rb'(?m)^    version: "[0-9]+\.[0-9]+\.[0-9]+"$'
    before, after = (re.subn(version, b"", manifest(rev)) for rev in ("HEAD^1", "HEAD"))
    return before == after and before[1] == 1


def app_input(path):
    return ((path.startswith("src/") and path.endswith(".blood")) or
            path in {"macos/Info.plist", "README.md", "bridges/baku/worlds/GUIDE.md"} or
            (path.startswith(("docs/", ".opencode/")) and path.endswith(".md")) or
            (path == "package.blood" and version_only()))


def affected(paths):
    if paths and all(path in PLAYER_ONLY for path in paths):
        return "player"
    # The standalone C/JS harness neither compiles nor reads Blood or its bundled prompts.
    if paths and all(app_input(path) for path in paths):
        return "app"
    return "all"


def film_inputs(paths):
    # Changes to the host, media ABI or runtime lookup must exercise all
    # desktop packages, including a normal pull request before release.
    return any(path.startswith(("bridges/bloodshot/", "examples/custom-film/", "src/film", "src/bloodshot",
                                "src/studio_host.", "tests/test_film_", "tests/test_character_film.",
                                "tests/test_bloodshot", "tests/test_directed_bloodshot.",
                                "scripts/crimson-film-code.", "scripts/package-"))
               or (path.startswith("scripts/") and "bloodshot" in path)
               or path in {"scripts/build-port-ffmpeg.sh", "scripts/build-macos-app.sh", "src/doctor.blood",
                           "ci/check-linux-film.sh", "ci/local-linux.sh", "ci/local-mac.sh",
                           "ci/orbstack.py", "ci/linux.Dockerfile",
                           "ci/local_windows.py", "ci/windows_bundle.py", "ci/windows_checks.py", "ci/start-windows-worker.ps1",
                           "src/mcp.blood", "src/board_planner.blood", "src/storyboard.blood",
                           "tests/test_mcp_direction.py", "tests/test_direction_examples.py"}
               for path in paths)


def api(path):
    return json.loads(subprocess.check_output(
        ["gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/{path}"], timeout=10))


def verified_run(repo, sha, tree):
    """Match the merged PR, its successful workflow, and the actual tested merge tree."""
    for pr in api(f"commits/{sha}/pulls"):
        if not (pr["merged_at"] and pr["merge_commit_sha"] == sha and
                pr["base"]["ref"] == "main" and pr["head"]["repo"]["full_name"] == repo):
            continue
        head = pr["head"]["sha"]
        runs = api(f"actions/workflows/build.yml/runs?event=pull_request&head_sha={head}&status=success")
        for run in runs["workflow_runs"][:3]:
            if (run["head_repository"]["full_name"] != repo or run["head_sha"] != head or
                    run["event"] != "pull_request" or run["conclusion"] != "success"):
                continue
            # GitHub often returns an empty pull_requests array after the branch
            # is deleted. Record the PR number in the successful gate instead.
            marker = f"Verified PR {pr['number']} tree {tree}"
            jobs = api(f"actions/runs/{run['id']}/jobs?per_page=100")["jobs"]
            if any(job["name"] == "linux-checks" and job["conclusion"] == "success" and
                   any(step["name"] == marker and step["conclusion"] == "success"
                       for step in job["steps"]) for job in jobs):
                return run["id"]
    return None


def main(root=ROOT):
    package_inputs.verify_inputs(root)
    event = os.environ["GITHUB_EVENT_NAME"]
    tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], text=True).strip()
    scope = "all"
    film = event == "pull_request"  # default to all desktops if the diff is unavailable
    try:
        if event == "pull_request":
            # GitHub checks out the merge commit. Compare with its first parent,
            # including both sides of renames, without the changed-files API limit.
            paths = subprocess.check_output(
                ["git", "diff", "--no-renames", "--name-only", "-z", "HEAD^1", "HEAD"])
            files = [os.fsdecode(p) for p in paths.split(b"\0") if p]
            film = film_inputs(files)
            scope = affected(files)
        elif event == "push" and os.environ["GITHUB_REF"] == "refs/heads/main":
            run = verified_run(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_SHA"], tree)
            if run:
                print(f"Reusing successful PR run {run} for identical tree {tree}")
                scope = "reuse"
    except (subprocess.SubprocessError, KeyError, ValueError, TypeError, OSError) as exc:
        print(f"Could not verify prior coverage ({type(exc).__name__}). Running all Linux checks.")
    print(f"Linux checks for {tree}: {scope}")
    with Path(os.environ["GITHUB_OUTPUT"]).open("a") as out:
        print(f"scope={scope}", file=out)
        print(f"tree={tree}", file=out)
        if film:
            print("film=true", file=out)


if __name__ == "__main__":
    main()
