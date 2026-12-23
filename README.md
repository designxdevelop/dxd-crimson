# DXD Crimson — Powered by Blood

**An open-source, agent-native marketing & video creation engine written in [Blood](https://blood-lang.org/).**

Crimson orchestrates the full modern creative pipeline from a single compiled Blood binary (`crimson`), a native **Model Context Protocol (MCP)** server for **OpenCode**, and a **Blood-served local Web Studio UI**:

- **Core Engine, Native Metal Desktop UI & HTTP/MCP Server** — Pure [Blood](https://blood-lang.org/) (`0.0.19`) with typed effects (`needs` / `fails`), `pkg/ui` + `pkg/ui/desktop` + `pkg/image` for a **100% native macOS Metal GPU desktop app (`Crimson.app`)** with macOS Keychain secret storage, `pkg/timeline` exact rational frame math, `pkg/http` local Web Studio server, and JSON-RPC 2.0 stdio MCP.
- **OpenCode Creative Director** — Ships with `opencode.json`, `.opencode/agents/director.md`, and `.opencode/skills/crimson-video/SKILL.md` wiring both `crimson mcp` and `ba mcp` (defaults to non-OpenAI models).
- **Google Gemini (Active AI Provider)** — Image generation (`gemini-2.5-flash-image` / `imagen-*`), Veo motion video generation (`veo-3.0-generate-preview`), and AI storyboard planning (`gemini-2.5-flash`) via `GEMINI_API_KEY`.
- **Baku (Headless Blender 5.3 + Psychoscript)** — Warm in-memory 3D marketing templates (`product_turntable`, `title_monolith`, `device_showcase`) with snapshots, `.blend` export, and MP4 rendering.
- **Blender 5.1+ CLI** — Direct headless `.blend` and procedural Python 3D rendering (`product_hero`, `title_card`, `image_card_3d`), plus one-command GUI handoff (`crimson blender open`).
- **DaVinci Resolve 21+** — Pure-Blood **FCPXML 1.11** and **CMX 3600 EDL** export (works in Free & Studio), plus live/headless **`ResolvePython`** scripting bridge (`sync`, LUT copy & application, and Deliver `render`).
- **FFmpeg Assembly** — Automated Ken Burns motion from still keyframes, format normalization (`16:9`, `9:16`, `1:1`, `4k`), kinetic title cards, audio muxing, master MP4 export, and visual contact sheets.

---

## Quickstart

### 1. Prerequisites

| Tool | Purpose | Required? |
| --- | --- | --- |
| [Blood](https://blood-lang.org/) (`0.0.19+`) | Compiles `bin/crimson` | Yes |
| `ffmpeg` | Video assembly, Ken Burns, title cards, contact sheets | Yes |
| [Baku](https://trybaku.com) (`ba`) | Fast headless Blender 5.3 Psychoscript 3D renders | Recommended |
| [Blender](https://www.blender.org/) (`5.1+`) | Custom `.blend` / Cycles / EEVEE renders & GUI handoff | Recommended |
| [DaVinci Resolve](https://www.blackmagicdesign.com/products/davinciresolve) (`21+`) | FCPXML import (Free/Studio) & `ResolvePython` live sync (Studio) | Optional |
| [OpenCode](https://opencode.ai/) | Agent-driven creative direction via MCP | Optional |
| `GEMINI_API_KEY` | Google Gemini Image Gen, Veo Video, Storyboard Planner | Optional |

### 2. Build & Verify

```sh
./scripts/build.sh
./bin/crimson doctor
```

Optionally symlink `crimson` into `~/.local/bin`:

```sh
./scripts/install-local.sh
```

### 3. Build & Install Native macOS App (`Crimson.app` in Dock)

Crimson ships a **100% pure Blood native Metal GPU macOS app** (zero Electron, zero WebView) that bundles the Blood binary, bridges, web studio, and OpenCode config, signs with your Apple `Developer ID Application` certificate (hardened runtime + timestamp), installs to `/Applications/Crimson.app`, and optionally pins to your Dock:

```sh
./scripts/build-macos-app.sh --pin-dock
```

Or launch the native Metal GPU window straight from your terminal:

```sh
./bin/crimson app
```

You can store `GEMINI_API_KEY` either in your shell environment or directly in **macOS Keychain** via the in-app **Settings** panel (`Cmd+,`).

### 4. Launch the Local Web Studio UI (Optional Browser Mode)

```sh
export GEMINI_API_KEY="your-key-here"   # optional for local 3D/FFmpeg runs
./bin/crimson studio --port 4310 --open
```

The Studio UI is served directly from the compiled Blood `pkg/http` binary at `http://127.0.0.1:4310` with zero Node/Electron build step.

### 4. CLI Workflow Example

```sh
# Create a new 16:9 launch reel project
crimson init "DXD Launch Reel" --id launch-01 --brief "Bold 15-second launch trailer" --aspect 16:9 --fps 30

# Expand the brief into a multi-shot marketing storyboard (Gemini or offline starter template)
crimson plan launch-01

# Render individual shots (Baku 3D, Blender 3D, Gemini image/Veo, or FFmpeg title card)
crimson baku run launch-01 shot-01 --preview
crimson render launch-01 --shot shot-04

# Or render all shots, assemble final MP4 + contact sheet, and export Resolve FCPXML/EDL
crimson render launch-01 --preview

# Sync timeline directly into DaVinci Resolve (or import exports/launch-01.fcpxml)
crimson resolve sync launch-01 --mode sync

# Ask OpenCode's Creative Director agent for pacing/copy feedback
crimson opencode direct launch-01 --prompt "Tighten shot durations for a punchier 10s X/Twitter cut"
```

---

## OpenCode + MCP Integration

`opencode.json` is pre-configured to expose both **Crimson** (`./bin/crimson mcp`) and **Baku** (`ba mcp`) as local MCP servers:

- **12 Native MCP Tools:** `crimson_doctor`, `crimson_list_projects`, `crimson_create_project`, `crimson_get_project`, `crimson_add_shot`, `crimson_generate_storyboard`, `crimson_generate_image`, `crimson_generate_video`, `crimson_render_baku`, `crimson_render_blender`, `crimson_assemble_video`, `crimson_resolve_export`.
- **MCP Resources:** `crimson://projects/<id>`
- **MCP Prompts:** `launch_reel`
- **Included OpenCode Agent & Skill:** `.opencode/agents/director.md` and `.opencode/skills/crimson-video/SKILL.md`.

---

## Architecture

See [ARCHITECTURE.md](ARCHITECTURE.md) for the canonical `project.json` schema, HTTP Studio API contract, Baku/Blender/Resolve bridge specifications, and MCP tool definitions.

```
dxd-crimson/
├── src/                # Pure Blood 0.0.19 CLI, timeline engine, HTTP Studio server, MCP server
├── bridges/
│   ├── baku/           # Blender 5.3 Psychoscript templates (product_turntable, title_monolith, device_showcase)
│   ├── blender/        # Headless Blender 5.1+ Python scene builder & renderer
│   └── resolve/        # DaVinci Resolve 21+ ResolvePython live/headless bridge
├── web/                # Local Web Studio UI (served directly by Blood pkg/http)
├── .opencode/          # OpenCode Director agent & Crimson skill
├── scripts/            # Build & local install scripts
└── tests/              # Blood unit tests, Python bridge tests, and full E2E pipeline script
```

## Provider Roadmap

- **Google Gemini (`gemini`)** — Active: Image generation, Veo video generation, Creative Director storyboarding (`GEMINI_API_KEY`).
- **Local 3D + NLE (`local_3d`)** — Active: Baku, Blender, DaVinci Resolve, FFmpeg (zero API usage).
- **Login with ChatGPT (`chatgpt_oauth`)** — Planned: Reserved provider slot for future OAuth sign-in.

## Testing

```sh
# Blood typecheck, unit tests, and lint
blood check && blood test && blood lint

# Bridge suite (Baku, Blender, Resolve)
python3 -m unittest -v tests/test_bridges.py

# Full end-to-end smoke test (CLI + Baku + Blender + FFmpeg + Resolve + MCP + HTTP Studio)
./tests/test_e2e.sh
```

## Security & Known Limitations

- **Localhost Studio Hardening:** `crimson studio` binds exclusively to `127.0.0.1`, enforces `Host` and `Origin` checks against DNS rebinding and CSRF, requires `application/json` on mutating requests, sandboxes served media (`nosniff` + `CSP: sandbox`), confines custom Baku scripts and Veo reference images to project/bridge directories, disables Blender `--disable-autoexec` on custom `.blend` files, and keeps `GEMINI_API_KEY` out of process arguments and redirect requests.
- **Known Limitations:**
  - `crimson studio` runs renders synchronously on the HTTP loop (background worker-lane concurrency is planned).
  - FFmpeg master assembly currently uses crisp hard cuts between shots; use the exported FCPXML 1.11 / DaVinci Resolve sync for NLE transitions, color grading, and finishing.

## License

MIT — see [LICENSE](LICENSE).
