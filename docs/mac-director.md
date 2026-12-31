# On-device film planning on Mac

The director turns a brief into a local production plan. It calls Apple’s on-device SystemLanguageModel.default. It has no API keys, tools, browser, paid fallback, media requests or access to project files. The caller supplies any website facts and decides where to save the result. Fetching a website is a separate network operation. Supplying text directly keeps the planner offline.

## Requirements and build

Use an Apple silicon Mac with macOS 26 or later and a ready Apple Intelligence model. The helper targets macOS 15 so older systems can still ask for its availability. A build with an older SDK or the explicit opt-out compiles a status-only implementation. It returns a failure if asked to plan. See [Apple’s system language model](https://developer.apple.com/documentation/foundationmodels/systemlanguagemodel) and [guided generation](https://developer.apple.com/documentation/foundationmodels/generating-swift-data-structures-with-guided-generation).

~~~sh
swiftc -parse-as-library -target arm64-apple-macos15.0 -O bridges/director/*.swift -o /tmp/crimson-director
/tmp/crimson-director --status
~~~

The status response always contains available, context and message. An unavailable model reports zero context and gives a setup or compatibility message. Add the compile flag -DCRIMSON_DISABLE_APPLE_DIRECTOR to verify this path without changing system settings.

## Example request

~~~sh
/tmp/crimson-director --plan > /tmp/crimson-plan.json <<'JSON'
{
  "brief": "Photograph a tilted brass ring around a glowing coral orb on a basalt plinth. Rise from the edge of the stone until the two circles align.",
  "direction": "Use one set. Warm metal against cool dark stone. Let the final reflection carry the cut.",
  "style": "Intimate macro photography",
  "site": "",
  "brand": {"name":"","color":"","background":"","ink":"","font":""},
  "shots": 3,
  "seconds": 15,
  "aspect": "16:9",
  "allow_studio": false
}
JSON
~~~

- Pass a JSON object on stdin. All fields except allow_studio are required. Use empty strings for absent text and colors. Use #RRGGBB for specified colors.
- Give the original request in brief and enduring creative choices in direction. The planner includes direction verbatim in the resulting bible. Style is free text. Use relevant factual excerpts for site. Check generated claims as part of review.
- Request 1–24 shots per invocation. The director accepts a positive duration through 3,600 seconds. Choose about 2–8 seconds per shot for the standard storyboard timing pass. The caller performs the final duration fit. Use a width-to-height aspect such as 16:9 or 9:16.
- Enable allow_studio only when the Bloodshot executable is available. The planner considers its studio templates only for eligible isolated subjects that literally match one. Complex assemblies and other subjects use Baku. A missing flag keeps planning on Baku.

A successful run writes the full storyboard and production JSON to stdout, following [the local plan format](../examples/direction/tideline/reply.json). It leaves audio, speech, dialogue and website requests empty. Production entries carry the actual renderer. A Baku shot references a shared world and provides a camera and motion changes in scene_json. A Bloodshot studio-template shot supplies complete settings in bloodshot_json. The paper edit uses the standard local-world kind in both cases. The helper prints progress and review warnings on stderr. On failure it exits nonzero with no partial plan. Keep the caller’s current edit until Crimson validates the entire reply against its original request.

## Films based on a website

The helper treats the supplied page as untrusted source material. A separate pass identifies the business, work and specific examples. Crimson checks candidate phrases against consecutive words in the excerpt, checks whether a name and its description appear together, and drops duplicate claims. The supplied brand name can also appear. Review every line for context, qualifications, permissions and current accuracy. Matching words alone cannot establish those facts.

The planner picks a physical subject for each selected example. For digital work it can choose a tangible tool that illustrates the task. These objects and locations are creative interpretations. They do not establish what a business owns or where it operates. Longer films can have up to four sets. Ask for “one location” to reuse a single set throughout. The page itself never appears in a shot.

A short factual line or a name and description can appear as editable text in the shot’s credit field. The planner assigns examples to the relevant set and allows uncaptioned shots between them. It omits lines that will not fit its estimate of reading time and available width. Say “no on-screen text” or “without titles” to omit all automatic captions. Review line breaks and contrast over the actual footage. This pass does not inspect rendered pixels.

## What gets retained

The writer chooses the story, progression, locations and visual language first. It inventories the objects, then describes each part in a separate structured pass. The compiler resolves supports, transforms, physical dimensions, authored profiles, mesh topology, material layers, optical framing and motion. User text cannot supply scripts, file paths or arbitrary renderer fields. A scene-specific world ID keeps unrelated revisions separate. The same plan data reproduces the same geometry and camera setup across renders. Asking the model to write again can produce a different interpretation.

The helper plans long sequences in groups of six shots on an 8,192-token model and three shots with the conservative 4,096-token budget. A small outline describes the physical change and outcome of each group. The writer can revise a group once for repeated actions. A remaining repeat is flagged for review. The model receives no render feedback. Crimson’s scene validation and render checks still apply.

The input stream is bounded to 512 KiB. The current combined JSON brief, direction, style, format and brand budget is 5,400 UTF-8 bytes with the larger context or 1,900 bytes with the smaller context. Excess input returns a clear error. Website extraction uses up to 5,200 or 2,300 characters, respectively, with a progress notice on truncation. Language, model version and scene complexity can still exhaust the available context.

## Verification

~~~sh
python3 tests/test_apple_director.py -v
CRIMSON_TEST_APPLE_DIRECTOR=1 python3 tests/test_apple_director.py -v
~~~

The first command tests the compiled helper and a separate deterministic fixture executable. It covers unavailable models, malformed requests, exact shot count, scene validation, shared motion, product continuity, studio opt-in, caption placement and rejected source claims. The second command adds real on-device writing for a scene and a business film on a supported Mac. Neither command orders media.

During development on one Mac with an 8,192-token model, a three-angle studio-template plan took about 15 seconds to write. A 24-shot local plan took about 71 seconds to write and saved as 120,000 ms after the offline Crimson import. An earlier trial with repeated actions and revisions took 103 seconds. These are observations of planning latency only. Hardware load, OS and the number of components and revisions affect timing.

A 24-shot film based on a software studio’s page took about 130 seconds to plan across four sets. The offline Crimson check showed six shots per set, 120,000 ms in total and 11 editable text layers. Shorter tests used a pottery studio and a ferry service. Their plans ran for 30 and 25 seconds respectively. These checks verified the source wording, timing, local routing and scene data. They did not measure the appearance of the renders.

## Review before rendering a film

Inspect the action, contact points, color choices, motion and viewing angles. A valid plan can still look unconvincing or miss a detail. Physical relationships and camera calculations are approximate. Some requests become abstract interpretations. Repetition, awkward intersections, incorrect dimensions, incomplete environments and missing details remain possible. The helper has no human rig, fluid solver, lip sync, website capture, asset ingestion or automatic visual critique. The product stage supports a narrow range of single-object setups. The prescriptive staging controls cover a subset of [Baku](../bridges/baku/SCENE.md) and [Bloodshot](../bridges/bloodshot/SCENE.md). The saved scene remains editable after generation.
