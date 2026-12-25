"""Offline CLI smoke test. Run after building bin/crimson. No network or Keychain keys."""
import json
import os
import subprocess
import sys
from stand_in import stand_in, isolated_home
import tempfile
from pathlib import Path

CRIMSON = Path(os.environ.get("CRIMSON_BIN", Path(__file__).resolve().parents[1] / "bin" / "crimson")).resolve()
PROVIDERS = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "zen": "OPENCODE_API_KEY",
    "gemini": "GEMINI_API_KEY",
}


def director():
    assert sys.argv[2:10] == ["run", "--standalone", "--agent", "director", "--model", "openai/gpt-6.3-astra", "--format", "json"]
    assert "private direction" not in " ".join(sys.argv)
    request = sys.stdin.read()
    if "simulate failure" in request:
        message = "synthetic-openai-credential"
        print(message, file=sys.stderr)
        print(json.dumps({"type": "error", "error": {"data": {"message": message}}}))
    else:
        assert "private direction" in request
        print(json.dumps({"type": "text", "part": {"text": "Use a tighter opening."}}))


def main():
    with tempfile.TemporaryDirectory(prefix="crimson provider test ") as tmp:
        home = Path(tmp)
        stub = stand_in(home, "opencode", __file__, "--director")
        env = dict(isolated_home(home), OPENCODE_BIN=stub.as_posix())
        env.update({variable: f"synthetic-{name}-credential" for name, variable in PROVIDERS.items()})

        def crimson(*args, success=True):
            result = subprocess.run(
                [str(CRIMSON), *args], cwd=home, env=env, capture_output=True, text=True, timeout=10
            )
            assert "synthetic-" not in result.stdout + result.stderr, "credential in CLI output"
            assert (result.returncode == 0) == success, f"Unexpected result from {args[0]}"
            return result.stdout

        status = json.loads(crimson("providers", "--json"))
        ready = {item["id"] for item in status if item["status"] == "ready"}
        assert set(PROVIDERS) <= ready
        # Both aliases supply a credential without an external lookup.
        zen = env.pop("OPENCODE_API_KEY")
        for alias in ("OPENCODE_ZEN_API_KEY", "ZEN_API_KEY"):
            env[alias] = zen
            statuses = json.loads(crimson("providers", "--json"))
            assert next(item for item in statuses if item["id"] == "zen")["status"] == "ready"
            del env[alias]
        env["OPENCODE_API_KEY"] = zen
        # A connected Zen account must not silently take over a new project.
        env["GEMINI_API_KEY"] = "no key"
        crimson("init", "Defaults", "--id", "defaults")
        defaults = json.loads((home / "projects/defaults/project.json").read_text())["provider"]
        assert all(defaults[k] == "gemini" for k in ("active", "images", "videos", "voices"))
        assert defaults["director"] == "" and defaults["gemini_text_model"] == "gemini-4-neon"
        env["GEMINI_API_KEY"] = "synthetic-gemini-credential"
        # Reject an unknown provider before a Keychain lookup or HTTP request.
        catalog = json.loads(crimson("models", "--provider", "invalid", success=False))
        assert catalog["error"] and not catalog["models"] and not catalog["id"]
        crimson("init", "Test Reel", "--id", "demo", "--provider", "openai", "--voices", "openai")
        project = home / "projects" / "demo" / "project.json"
        assert json.loads(project.read_text())["provider"]["active"] == "openai"
        crimson(
            "provider", "demo", "--active", "zen", "--model", "claude-sonnet-5-6",
            "--director", "gemini", "--director-model", "gemini-4-neon",
            "--images", "openai", "--image-model", "gpt-image-test",
            "--voice-model", "gpt-realtime-test",
            "--video-model", "gemini-omni-test", "--music-model", "lyria-test",
        )
        crimson("plan", "demo", "--template")
        saved = project.read_text()
        assert "synthetic-" not in saved
        current = json.loads(saved)
        settings = current["provider"]
        assert settings["active"] == "zen" and settings["voices"] == "openai"
        assert settings["zen_model"] == "claude-sonnet-5-6" and current["shots"]
        assert settings["director"] == "gemini" and settings["director_model"] == "gemini-4-neon"
        assert settings["images"] == "openai" and settings["openai_image_model"] == "gpt-image-test"
        assert settings["openai_voice_model"] == "gpt-realtime-test"
        assert settings["gemini_video_model"] == "gemini-omni-test"
        assert settings["gemini_music_model"] == "lyria-test"
        crimson("provider", "demo", "--director", "openai", "--director-model", "sk-test", success=False)
        assert project.read_text() == saved
        # The explicit model invokes the local stub even on a direct-provider project.
        command = ["opencode", "direct", "demo", "--model", "openai/gpt-6.3-astra", "--prompt"]
        assert "Use a tighter opening." in crimson(*command, "private direction")
        crimson(*command, "simulate failure", success=False)
        assert project.read_text() == saved
        crimson("provider", "demo", "--director", "opencode", "--director-model", "openai/gpt-6.3-astra")
        updated = json.loads(project.read_text())["provider"]
        assert updated["director"] == "opencode" and updated["director_model"] == "openai/gpt-6.3-astra"
        assert updated["active"] == "zen" and updated["zen_model"] == "claude-sonnet-5-6"
        assert "Use a tighter opening." in crimson("opencode", "direct", "demo", "--prompt", "private direction")
        # Each task except music can use a different Zen model.
        crimson(
            "provider", "demo", "--active", "zen", "--model", "gemini-4-neon",
            "--director", "zen", "--director-model", "claude-sonnet-5-6",
            "--images", "zen", "--image-model", "gemini-nano-banana-3",
            "--videos", "zen", "--video-model", "veo-3.1-fast",
            "--voices", "zen", "--voice-model", "grok-voice-tts-1.0",
            "--image-video", "zen", "--image-video-model", "seedance-2.5",
            "--caption-model", "whisper-large-v3",
        )
        crimson("plan", "demo", "--template")
        saved = project.read_text()
        assert "synthetic-" not in saved
        config = json.loads(saved)["provider"]
        assert all(config[task] == "zen" for task in ("active", "director", "images", "videos", "voices"))
        assert config["zen_model"] == "gemini-4-neon"
        assert config["director_model"] == "claude-sonnet-5-6"
        assert config["zen_image_model"] == "gemini-nano-banana-3"
        assert config["zen_video_model"] == "veo-3.1-fast"
        assert config["zen_voice_model"] == "grok-voice-tts-1.0"
        assert config["image_video"] == "zen" and config["image_video_model"] == "seedance-2.5"
        assert config["zen_caption_model"] == "whisper-large-v3"
        assert config["openai_image_model"] == "gpt-image-test"
        assert config["gemini_music_model"] == "lyria-test"
        crimson("provider", "demo", "--image-model", "oc_sk_never-save-a-key", success=False)
        assert project.read_text() == saved
    print("Provider CLI smoke test passed")


if __name__ == "__main__":
    director() if sys.argv[1:2] == ["--director"] else main()
