# Models, providers and Director

Add keys in **Settings**, then open **Choose providers & models**. Select a provider for a task and click the model name. The current choice appears first with a checkmark. Type part of a name, such as `GPT mini`, then click a result or use **↑**, **↓** and **Enter**. **Esc** dismisses the search. To use an unlisted model, paste its full ID and click **Use custom ID**. For Director and image-to-video, choose a specific provider to override **Automatic**.

Choose **Save** to keep the choices in this project. **Default models** on the home screen sets the starting choices for new projects. You can also check **Also use these models for new projects** while saving an existing project’s choices. New projects start with direct Gemini for writing, direction, images, video, voice and music. Adding another key leaves these choices in place until you select a different provider.

The desktop app stores credentials in the macOS Keychain, Windows Credential Manager or the Linux desktop keyring. If the Linux keyring is unavailable, Crimson uses an owner-only file. An environment variable for that provider takes precedence over a saved key. **Forget saved key** removes the local copy. If **Environment** still appears, unset the provider’s environment variable and restart Crimson to disconnect it.

| Planner | Environment variable | Default model | Automatic Director |
| --- | --- | --- | --- |
| Google Gemini | `GEMINI_API_KEY` | `gemini-4-neon` | Built in |
| OpenAI | `OPENAI_API_KEY` | `gpt-6.3-astra` | Built in |
| Anthropic | `ANTHROPIC_API_KEY` | `claude-sonnet-5-6` | Built in |
| OpenCode Zen | `OPENCODE_API_KEY` | `gpt-5.4-mini` | Built in |

Gemini also accepts `GOOGLE_API_KEY`. Zen checks `OPENCODE_API_KEY`, `OPENCODE_ZEN_API_KEY` and `ZEN_API_KEY` in that order before the saved key. Use the plain ID for a built-in model, such as `gpt-5.4-mini`, `claude-sonnet-5-6` or `gemini-4-neon`. A Zen key lets Crimson call [OpenCode Console](https://opencode.ai/docs/console/models/) directly, including Google models, without separate vendor keys.

## Check model access

Searching the list works offline. Choose **Refresh models** to request available model IDs from linked providers. A catalog request sends the provider its credential. It sends no project data and starts no generation. If a refresh fails, you can still use the last available list or enter a custom ID.

Use `crimson providers --json` to check for local credentials, `crimson models --provider zen` to test one account’s catalog access, or `crimson models` for every linked provider. Zen returns [models available to the key’s workspace](https://opencode.ai/docs/console/api/models/). The `models` array contains all compatible IDs. The `images`, `videos`, `voices` and `captions` arrays identify media choices.

A 401 means the provider rejected the credential. Check for an environment variable overriding a newly saved key. For a 403, grant the key permission to list models. On Zen service accounts this is **Models → Read**. A manual ID still works when the account can run the model without listing it. Generation can incur charges and requires model access and sufficient credit.

## Starter kits

Pick a **Recommended kit** in Models to fill in the eight task rows. Crimson prefers a linked provider that offers the suggested model. If a model is unavailable, the picker can keep a compatible alternative. Review the rows before saving. A kit changes model choices only. It leaves your canvas, edit, existing media and clip lengths alone.

| Task | Quick Draft | Product Demo | Social Reel | Cinematic |
| --- | --- | --- | --- | --- |
| Storyboard | GPT 5.4 Mini | Gemini 4 Neon | Claude Sonnet 5.6 | Claude Opus 5.6 |
| Director | Claude Haiku 5.5 | Claude Sonnet 5.6 | GPT 5.4 Mini | GPT 6.3 Astra |
| Still images | Nano Banana 2.1 | Nano Banana 3 | GPT Image 2.5 Sunburst | Nano Banana 3 |
| Text to video | Grok Imagine 1.5 Lite | Gemini Omni 1.2 Flash | Seedance 2.5 Flash | Veo 3.1 |
| Image to video | Seedance 2.5 Flash | Seedance 2.5 | Grok Imagine 1.5 | Seedance 2.5 |
| Voiceover | Gemini 3.8 Flash Lite TTS | Gemini 3.8 Flash TTS | Grok Voice TTS 1.0 | Gemini 3.8 Flash TTS |
| Captions | Whisper Large v3 Turbo | Whisper Large v3 Turbo | Whisper Large v3 Turbo | Whisper Large v3 |
| Music | Lyria 3 Clip Preview | Lyria 4 | Lyria 3 Clip Preview | Lyria 4 |

To reuse a custom mix, choose **Save kit…**, enter a unique name, then choose **Add kit** and **Save**. Each device or browser can keep up to 32 custom kits. Kits store model choices only. Deleting a kit also takes effect when you save.

## Use Zen for several tasks

Choose **Use Zen for all supported tasks** to route the storyboard, Director, stills, both video tasks, voiceover and captions through one Zen key. Check the selected models and save. For music, import a track or add a separate Gemini key to generate one.

The following command saves choices on an existing project. It makes no generation requests.

```sh
crimson provider launch --active zen --model gemini-4-neon \
  --director zen --director-model claude-sonnet-5-6 \
  --images zen --image-model gemini-nano-banana-3 \
  --videos zen --video-model gemini-omni-1.2-flash \
  --image-video zen --image-video-model veo-3.1-fast \
  --voices zen --voice-model gemini-3.8-flash-tts \
  --caption-model whisper-large-v3-turbo
```

- **Writing and editing** use [Responses, Messages, Chat Completions or Gemini generateContent](https://opencode.ai/docs/console/api/inference/) according to the model family.
- **[Stills](https://opencode.ai/docs/console/api/images/)** include Nano Banana 3 and 2.1, GPT Image 2.5 Sunburst, Grok Imagine Image, MiniMax H3 Image and Seedream 5.5. Nano Banana and MiniMax request 1K, 2K or 4K based on the canvas’s longer side. Size options and prices vary by model. Crimson stores generated stills as PNG files.
- **[Narration](https://opencode.ai/docs/console/api/inference/)** uses the selected model’s voice list. Gemini TTS defaults to `Kore`, Grok Voice to `eve`, Kokoro to `af_heart`, Sonic to `helpful woman` and Voxtral to `en_paul_neutral`. For Gemini TTS through Zen, Crimson saves delivery notes in the project but sends only the script because Zen adds those notes to the spoken text. Choose Gemini directly to use delivery notes. Crimson accepts up to 60,000 UTF-8 bytes of script per Zen voice clip. Individual providers may accept less.

### Text to video and image to video

**Text to video** uses `--videos` and `--video-model` for a written prompt. When a still supplies the first frame, **Image to video** can use a separate provider and model through `--image-video` and `--image-video-model`. Choose **Automatic** or run `crimson provider launch --image-video auto` to use the text-to-video settings for both tasks.

Crimson accepts a local PNG, JPEG or WebP first frame up to 20 MiB for [Zen video generation](https://opencode.ai/docs/console/api/videos/). It requests the shortest supported take that covers the timeline clip. For example, a five-second Veo shot requests a six-second generation. Split a shot longer than the model’s maximum before sending it.

| Zen model family | Generation length per request |
| --- | --- |
| Gemini Omni 1.2 Flash | 3–15 seconds |
| Veo 3.1 and Fast | 4, 6 or 8 seconds |
| Seedance 2.5 and Flash | 4–30 seconds |
| Grok Imagine Video 1.5 and Lite | 1–15 seconds |
| MiniMax H3 Video, Highspeed and Lite | 4–15 seconds |

Crimson checks submitted video jobs for up to 30 minutes and accepts an MP4 up to 512 MiB. If a job times out or the download fails, check OpenCode Console before submitting again. A second generation can incur another charge.

## Sound effects

**Offline sounds.** Open **Effect → All effects** for Blood Sound and Bloodsynth presets. [Preview and place effects](editing.md#sound-effects) or [play the instruments with a MIDI keyboard or pads](editing.md#midi-keyboards-and-drum-pads). Both engines work without an account, API key or network connection.

**Described effects.** For a custom sound, Crimson can also use ChatGPT’s Sound through Codex.

1. Install [Codex](https://github.com/openai/codex) and sign in with ChatGPT once.
2. Choose **Effect → Describe with ChatGPT**, describe the sound, say how long it is and press **Make effect**. Or run `crimson audio effect PROJECT --prompt "A heavy door slams in a stone hall"`. Write **Feedback for the next take** and press **Rerun effect** to make a new take from it.

A described effect takes about ten seconds and lasts up to thirty. It counts toward your plan limits. Crimson sends the description to OpenAI. You can always use the local sound library or import your own sound files.

## Timed captions

**Offline subtitles** work with no key. In Motion, choose **Text → Import SRT or VTT…**. To send the visible captions to Resolve, choose **Export → Captions & timeline files → Export SRT**, then import that file into the Resolve timeline.

**Paid transcription** uses the latest exported MP4 or MOV. In the desktop app, export the video with sound, open **Captions & timeline files** in Export and choose **Send audio to Zen & transcribe**. Check **Add editable captions to Motion** if you want to edit the cues in the project. Otherwise the result remains a separate SRT file.

The CLI supports the same workflow for a project named `launch`. Choose the command that matches your source.

```sh
crimson captions launch --import dialogue.srt --layers
crimson captions launch --transcribe --layers
crimson captions launch
```

The first command imports a UTF-8 SRT up to 2 MiB. The second starts paid transcription. Omit `--layers` from either to save only the sidecar. Each import or generation can add up to 10,000 editable cues in groups of 1,000. The last command exports visible Motion captions. The CLI prints the saved SRT path.

Choose `whisper-large-v3-turbo` or `whisper-large-v3` with `crimson provider launch --caption-model MODEL`. Crimson uses the returned segment or word times and refuses an untimed transcript.

FFmpeg extracts the first mixed audio track to a private, temporary 16 kHz mono AAC file. Crimson checks for silence and [Zen’s 25 MiB multipart request limit](https://opencode.ai/docs/console/api/inference/) before sending the audio. Video frames, chapters and source filenames stay on your computer. Listen for any private background conversation before sending the mix, and re-export after editing so the timings match.

## Plan and direct

These examples assume a project named `launch`. To preserve an existing edit, make a copy before planning. A new storyboard replaces the shots and generated audio while keeping imported sound.

```sh
crimson providers
crimson provider launch --active anthropic
crimson plan launch --brief "Introduce the studio in 15 seconds" --style upbeat
crimson opencode direct launch --prompt "Slow the opening down. Give shot-01 a two-word headline and let shot-02 fade in."
```

Choose **From the brief** for a direction specific to your video. A long storyboard carries that direction into each section. You can also choose `--style calm`, `upbeat`, `cinematic`, `hype` or your own words. The choice stays with the project. The calm preset avoids punches, flashes and fast cuts. Use `--shots 8` to ask for eight shots.

For offline work use `crimson plan launch --template`. A Gemini project without a key also receives the starter storyboard through the CLI. An explicit OpenAI, Anthropic or Zen selection with no key fails without changing providers.

Choose image and voice generation separately with `crimson provider launch --images openai --voices openai`. Either field can also be `gemini` or `zen`. Changing the planner alone never makes footage, buys a voiceover or starts an export.

- OpenAI images use [GPT-Image-2.5 Flare](https://developers.openai.com/api/docs/models/gpt-image-2.5-flare) by default, model ID `gpt-image-2.5-flare`.
- OpenAI speech uses [GPT-Realtime-2.1 mini](https://developers.openai.com/api/docs/models/gpt-realtime-2.1-mini) by default, model ID `gpt-realtime-2.1-mini`. The planner chooses from its supported voices, with `marin` as the fallback.
- Gemini speech keeps its own voice list and `Kore` fallback.

## Choose a separate Director

Set the Director provider and model independently of the planner. For example, use OpenAI to plan, Anthropic to revise the cut and Gemini for narration. The Director never changes the project's planner, image or voice settings.

```sh
crimson provider launch --active openai --model gpt-6.3-astra \
  --director anthropic --director-model claude-sonnet-5-6 \
  --images openai --image-model gpt-image-2.5-flare \
  --voices gemini --voice-model gemini-3.8-flash-tts \
  --video-model gemini-omni-1.2-flash --music-model lyria-4
```

Run `crimson provider launch` to inspect the saved choices. Image, voice and video model flags apply to their selected providers.

- **Automatic** follows the storyboard provider and model. New projects use Gemini 4 Neon unless you saved different defaults.
- **OpenAI, Anthropic, OpenCode Zen and Gemini** use their respective API keys for built-in editing. Enter a plain model ID. Leaving that ID empty uses the project's saved text model for the chosen provider.
- **OpenCode CLI** uses OpenCode’s own authentication and a qualified model such as `openai/gpt-6.3-astra`. A one-time `--model provider/model` on `crimson opencode direct` takes precedence over the saved route and leaves it unchanged.

## What the Director can do

The built-in Director can answer creative questions and edit existing clips. It can change titles, transitions, shot order and duration, the words worlds, pictures and film are made from, who is in them and what is said, camera moves on pages and still images, audio start times, names and volume. A request can contain up to 64 field changes. Numeric values are range checked and timing snaps to frames. The whole edit is rejected if a change is invalid or the saved project has changed while the provider was responding.

The built-in Director receives the request and a text summary of the project, brand, canvas, shots and audio timing. It cannot run commands, select arbitrary paths, delete clips, generate media or export. Storyboard planning sends the brief, format and applicable brand or website details. A website in a brief is read before planning. Avoid putting credentials, private links or confidential material in prompts or project copy.

The OpenCode Director sees what it makes. It builds the scene of a [world](worlds.md), gets pictures of it and corrects it, and it looks at finished clips before it decides on another take. Choose a model that takes images. One request may run for forty minutes.

For an agent with MCP tools, install and authenticate OpenCode separately. Specify a provider-qualified OpenCode model to select its CLI explicitly from any project.

```sh
crimson opencode direct launch --model openai/gpt-6.3-astra --prompt "Review the timing and suggest cuts. Leave the project unchanged."
```

The external Director uses OpenCode’s own model access and permission settings. It can use the `crimson_*` tools in the active workspace, including canvas, motion and delivery. See [skills/crimson/SKILL.md](../skills/crimson/SKILL.md) for the portable skill, examples and tool reference. A Zen API key works directly without installing the OpenCode CLI.

## Data handling

- Save keys in Settings or a trusted environment. Keep them out of CLI arguments, MCP calls, project files, screenshots and support logs.
- Crimson routes direct API calls to fixed HTTPS destinations. Keys and request bodies travel over a private process pipe. Responses and error messages are checked before a result reaches a job or timeline.
- The [OpenAI Responses API](https://developers.openai.com/api/docs/guides/structured-outputs/) uses `store: false`. [Anthropic Messages](https://platform.claude.com/docs/en/build-with-claude/structured-outputs) and OpenAI both receive a JSON schema. The selected provider’s data and retention terms apply.
- When Gemini supplies a signed media URL, Crimson follows the redirect without the API key. The transfer must remain on HTTPS.
