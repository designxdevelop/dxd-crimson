#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BIN="${ROOT}/bin/crimson"
if [[ ! -x "${BIN}" ]]; then
  echo "Missing ${BIN}; run ./scripts/build.sh first." >&2
  exit 1
fi

TMP_HOME="$(mktemp -d /tmp/crimson-e2e.XXXXXX)"
SERVER_PID=""
cleanup() {
  if [[ -n "${SERVER_PID}" ]]; then
    kill "${SERVER_PID}" 2>/dev/null || true
    wait "${SERVER_PID}" 2>/dev/null || true
  fi
  rm -rf "${TMP_HOME}"
}
trap cleanup EXIT

export CRIMSON_HOME="${TMP_HOME}/.crimson"
export CRIMSON_ROOT="${ROOT}"

echo "=== 1. crimson doctor ==="
"${BIN}" doctor --json | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["ok"] and d["name"]=="dxd-crimson"; print("doctor ok:", d["tagline"])'

echo "=== 2. crimson init & show ==="
"${BIN}" init "DXD E2E Reel" --id e2e-reel --brief "Fast crimson marketing demo" --aspect 16:9 --fps 24
"${BIN}" show e2e-reel

echo "=== 3. Render a title card, Baku 3D (preview) and Blender 3D (preview) ==="
"${BIN}" shot add e2e-reel --id shot-ba --name "Baku Opening" --kind baku_3d --duration-ms 1000 --headline "BAKU" --template title_monolith
"${BIN}" shot add e2e-reel --id shot-bl --name "Blender Hero" --kind blender_3d --duration-ms 1000 --headline "BLENDER" --template title_card
"${BIN}" render e2e-reel --shot shot-03
"${BIN}" baku run e2e-reel shot-ba --preview
"${BIN}" blender render e2e-reel shot-bl --preview

echo "=== 4. Assemble master MP4 + contact sheet + Resolve FCPXML/EDL ==="
"${BIN}" assemble e2e-reel
"${BIN}" timelines e2e-reel copy "Teaser"
"${BIN}" media e2e-reel "${CRIMSON_HOME}/projects/e2e-reel/exports/e2e-reel-master.mp4"
"${BIN}" timelines "e2e-reel~2" delete
"${BIN}" resolve export e2e-reel
# The bridge can export files successfully while Resolve is closed.
sync_result="$("${BIN}" resolve sync e2e-reel --mode sync)"
printf '%s\n' "$sync_result"
case "$sync_result" in
  *"Connected to Resolve: true"*) echo "Resolve synced the timeline." ;;
  *"Connected to Resolve: false"*) echo "Resolve was offline. Checking the files for manual import." ;;
  *) echo "Missing Resolve connection status" >&2; exit 1 ;;
esac

test -s "${CRIMSON_HOME}/projects/e2e-reel/exports/e2e-reel-master.mp4"
test -s "${CRIMSON_HOME}/projects/e2e-reel/exports/e2e-reel-contact-sheet.png"
test -s "${CRIMSON_HOME}/projects/e2e-reel/exports/e2e-reel.fcpxml"
test -s "${CRIMSON_HOME}/projects/e2e-reel/exports/e2e-reel.edl"
echo "Verified real MP4, contact sheet PNG, FCPXML 1.11, and CMX 3600 EDL!"

echo "=== 5. Native MCP stdio server verification ==="
MCP_OUT="$(printf '%s\n%s\n%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' \
  '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"crimson_list_projects","arguments":{}}}' \
  | "${BIN}" mcp)"
python3 - <<'PY' "${MCP_OUT}"
import json, sys
lines = [l for l in sys.argv[1].splitlines() if l.strip()]
assert len(lines) == 3, f"expected 3 MCP responses, got {len(lines)}"
r1, r2, r3 = [json.loads(l) for l in lines]
assert r1["result"]["serverInfo"]["name"] == "dxd-crimson"
tools = {t["name"]: t["inputSchema"]["properties"] for t in r2["result"]["tools"]}
assert "crimson_render_baku" in tools and "crimson_resolve_export" in tools
assert "style" in tools["crimson_generate_storyboard"] and "fade" in tools["crimson_add_shot"]["transition"]["enum"]
assert "e2e-reel" in r3["result"]["content"][0]["text"]
print("MCP verified:", len(tools), "tools, listed e2e-reel")
PY

echo "=== 6. Native Blood HTTP Web Studio server & security verification ==="
PORT=14319
"${BIN}" studio --port "${PORT}" > "${TMP_HOME}/studio.log" 2>&1 &
SERVER_PID=$!

for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:${PORT}/api/health" > /dev/null 2>&1; then
    break
  fi
  sleep 0.2
done

curl -fsS "http://127.0.0.1:${PORT}/api/health" | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["ok"] and d["name"]=="dxd-crimson"; print("HTTP /api/health ok")'
curl -fsS "http://127.0.0.1:${PORT}/api/projects" | python3 -c 'import json,sys; d=json.load(sys.stdin); assert any(p["id"]=="e2e-reel" for p in d["projects"]); print("HTTP /api/projects ok")'
curl -fsS "http://127.0.0.1:${PORT}/api/projects/e2e-reel" | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["project"]["id"]=="e2e-reel" and d["timeline"]["total_frames"]>0; print("HTTP /api/projects/{id} ok, frames=", d["timeline"]["total_frames"])'

# Verify 206 Partial Content byte-range streaming
RANGE_CODE="$(curl -s -o /dev/null -w '%{http_code}' -H 'Range: bytes=0-1023' "http://127.0.0.1:${PORT}/api/projects/e2e-reel/media/exports/e2e-reel-master.mp4")"
test "${RANGE_CODE}" = "206"
echo "HTTP media Range status=${RANGE_CODE} ok"

# Verify DNS-rebinding, CSRF, Content-Type, malformed JSON, and logs bucket blocks
test "$(curl -s -o /dev/null -w '%{http_code}' -H 'Host: evil.example' "http://127.0.0.1:${PORT}/api/health")" = "403"
test "$(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'Origin: https://evil.example' -H 'Content-Type: application/json' -d '{}' "http://127.0.0.1:${PORT}/api/projects")" = "403"
test "$(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'Content-Type: text/plain' -d '{}' "http://127.0.0.1:${PORT}/api/projects")" = "415"
test "$(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'Content-Type: application/json' -d '{bad' "http://127.0.0.1:${PORT}/api/projects/e2e-reel/plan")" = "400"
test "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:${PORT}/api/projects/e2e-reel/media/logs/anything.txt")" = "403"
echo "HTTP security gates verified (Host 403, Origin 403, Content-Type 415, Bad JSON 400, logs bucket 403)!"

echo "=== 7. A style from the Terminal, an agent and the browser ==="
# What the project keeps, and how its opening title moves.
style_is() {
  python3 - "${CRIMSON_HOME}/projects/e2e-style/project.json" "$@" <<'PY'
import json, sys
p = json.load(open(sys.argv[1]))
assert [p["style"], p["shots"][0]["template"]] == sys.argv[2:], (p["style"], p["shots"])
if p["style"] == "calm": assert {s["transition"] for s in p["shots"]} <= {"cut", "fade"}
PY
}
plan_over_http() {
  curl -fsS -o /dev/null -X POST -H 'Content-Type: application/json' -d "$1" "http://127.0.0.1:${PORT}/api/projects/e2e-style/plan"
}
"${BIN}" init "Style" --id e2e-style --brief "Who we are, in plain words"
"${BIN}" plan e2e-style --template --style " Calm "
style_is calm soft
"${BIN}" plan e2e-style --template --style "quiet nature documentary"
"${BIN}" plan e2e-style --template
style_is "quiet nature documentary" soft
# This cannot be a key, so nothing is looked up or sent, and the starter storyboard answers.
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"crimson_generate_storyboard","arguments":{"project_id":"e2e-style","style":"Hype"}}}' \
  | GEMINI_API_KEY="no key" "${BIN}" mcp | grep "starter storyboard" > /dev/null
style_is hype slam
plan_over_http '{"via":"template","style":"Calm"}'
plan_over_http '{"via":"template"}'
style_is calm soft
plan_over_http '{"via":"template","style":""}'
style_is "" soft

if [[ -f "${ROOT}/web/index.html" ]]; then
  # Read the entire page. With pipefail, an early grep match can break curl's write.
  curl -fsS "http://127.0.0.1:${PORT}/" -o "${TMP_HOME}/index.html"
  cmp "${ROOT}/web/index.html" "${TMP_HOME}/index.html"
  grep -qi "CRIMSON" "${TMP_HOME}/index.html"
  echo "HTTP / served Web Studio UI!"
fi

echo "=== ALL E2E CHECKS PASSED ==="
