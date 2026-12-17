# CPU Prompt Studio

An independent fork of Video Studio with a new, local prompt-to-video app. **Open http://127.0.0.1:42096.** Run `start-prompt-cpu.ps1`; do not use the inherited Studio launchers.

## What it does

Enter a prompt, select a CPU renderer, and make a 3–12 second visual clip. DeepSeek interprets the prompt; local CPU renderers make the video. The GUI includes size/frame-rate controls, a single-worker queue, persistent job history, logs, video playback/download, saved plans and resume for interrupted/failed jobs. No source video or narration generation is used.

Dropdown:

- **STAGE · 3D scene:** inherited Three.js/Atlas STAGE runtime and its scene template. Headless Chrome is forced to SwiftShader and the renderer identity is checked on every job. A room adapter builds actual tiled floors/walls and optional requested columns, doorway/window. The driver probe must pass before STAGE appears.
- **Motion graphics · charts & slides:** inherited `app/studio/charts.py`, with explicit prompt numbers preserved, timed slides and CPU FFmpeg encoding.
- **Headline card:** the inherited chart/card renderer and CPU FFmpeg.

GPU-only engines such as WanGP/diffusion, Unreal and local learned 3D/depth models are not offered. Other inherited rungs without a verified isolated CPU adapter are also not offered; this is an explicit allowlist, not the old automatic fallback ladder.

## Prompt planning and limits

The default planner is **DeepSeek Flash**, using the official JSON-output API. It can interpret subjects outside the old keyword list and compose them from groups of boxes, spheres, cylinders, cones and toruses. Groups support parenting and deterministic rotate, swing, bob, translate and pulse animations. The model chooses layout, colors, subject/set roles and camera direction/movement; trusted renderer code fits the camera to the subjects. This is stylized primitive 3D, not unrestricted photorealistic video or a guarantee of perfect anatomy/physics.

DeepSeek uses API credits. Each plan takes one call, with at most one additional repair call if validation fails (7,000 maximum output tokens per call, 120-second request timeout). Auth/rate-limit/balance failures do not trigger repeated calls or an offline fallback. The original prompt is checkpointed before the call; validated scene data and usage receipts are saved before rendering. Completed plans are reused on resume, without calling DeepSeek again.

The API key is read from `DEEPSEEK_API_KEY` or the existing Windows Credential Manager entry `ExplainerStudio / deepseek_api_key`, **read-only**. The existing Studio's code, config and service are never loaded or modified. Keys never reach browser responses, logs, saved scene JSON or Git. Model override: `CPU_DEEPSEEK_MODEL`; default is `deepseek-flash`. Only the official `https://api.deepseek.com/chat/completions` endpoint is used.

Model output is data only. Validation rejects unknown/executable fields, external assets, nonfinite/excessive geometry, unsupported shapes, missing/cyclic parents, empty subject scenes, and chart numbers not present in the prompt. Scene complexity is bounded to 16 groups and 80 meshes. The GUI shows the model's summary and stated limitations. All renderer flags, paths, duration, fps and dimensions remain server-controlled; software rendering is still verified on every STAGE job.

The old vocabulary planner remains available only by explicitly setting `"planner":"offline"` in API requests. Missing credentials or failed DeepSeek requests do not silently substitute it. Videos remain silent.

Examples:

```text
A stone temple room with a tiled floor, columns and a doorway. Warm light. Dolly camera.
A friendly orange robot waves its right arm beside a blue teapot on a wooden table.
A stylized capybara walks beside two mushrooms on green ground. Track the camera.
Apples: 10, Oranges: 20, Pears: 15
```

CPU defaults are 640×360, 12 fps, 4 seconds. Higher resolution/frame rate is slower. Room scenes currently require landscape. These are software 3D renders, not text-to-video diffusion.

## Start and setup

The prepared installation uses `.venv-cpu` with read-only access to this PC's already installed Python packages. No global packages or existing services were changed. For a fresh machine:

```powershell
cd F:\code\prompt-video-cpu
python -m venv .venv-cpu
.\.venv-cpu\Scripts\python.exe -m pip install -r cpu_gui\requirements.txt
.\.venv-cpu\Scripts\python.exe -B cpu_gui\setup.py
.\start-prompt-cpu.ps1
```

Requires Python 3.12+, Node.js 22+ (built-in WebSocket), Chrome or Edge, FFmpeg and ffprobe on PATH. Setup downloads the exact Three.js 0.187.0 files used by the inherited Atlas runtime, plus its MIT license, into ignored `cpu_gui/vendor/`; their URLs/hashes are recorded. Runtime rendering serves these local files and does not fetch CDN scripts/fonts.

The launcher changes to its own absolute directory, so it also works when invoked from another working directory. Optional `-OpenBrowser` opens the GUI. The port is pinned in `cpu_gui/config.json`; if occupied, startup exits clearly and leaves its holder alone. It never silently selects another port. Bind is localhost only. Renderers use their own ephemeral localhost static/CDP ports and dedicated profiles under this fork's workspace.

## Architecture and isolation

`cpu_gui/server.py` is a new Flask app, independent of the inherited Studio application. `planner.py` validates request parameters and retains the opt-in offline planner. `deepseek.py` interprets prompts and validates data-only scene graphs; `scenegraph.js` builds them using the inherited STAGE runtime. Planning runs inside the existing single-worker queue. `core.py` checkpoints accepted plans, calls the isolated STAGE adapter or inherited standalone chart module, and verifies output. `render_cpu.mjs` enforces SwiftShader and CPU `libx264`. No old pipeline/config, GPU lock, models, queues, profiles or services are loaded. Only the explicitly requested DeepSeek credential is read from the OS vault. All generated data stay under ignored `cpu_workspace/`.

STAGE checks software driver identity, dimensions, duration, frame count, nonblank sampled frames, visible motion and a full FFmpeg decode. This is technical QA, not an AI vision or semantic correctness guarantee. Generated JS comes only from bundled templates and JSON, never executable prompt text.

## API

- `GET /health`, `/api/engines`, `/api/jobs`
- `POST /api/jobs`: JSON with `prompt`, `engine` (`stage`, `motion`, `card`), `duration`, `fps`, `resolution`.
- `GET /api/jobs/<id>`: state, saved plan, progress, log, verification and video URL.
- `POST /api/jobs/<id>/resume`: failed/interrupted jobs only, keeps the plan and completed STAGE frames.
- `GET /api/jobs/<id>/video[?download=1]`: only verified jobs are served.

## Checkpoints and tests

Each job saves `plan.json` before queueing, then `status.json`, logs, rendered frames and `verification.json`. On restart, queued/running jobs become interrupted; resume is explicit. STAGE resumes its exact saved frame plan; the flat renderers rerender their slides. Project handoff is in `CPU_GUI_CHECKPOINT.md`, with git commits as implementation checkpoints.

```powershell
.\.venv-cpu\Scripts\python.exe -B -m unittest cpu_gui.test_app cpu_gui.test_deepseek -v
# With this GUI running on 42096; generates new local example jobs:
.\.venv-cpu\Scripts\python.exe -B -m cpu_gui.smoke
# Explicit LIVE DeepSeek API + CPU render tests (uses API credits):
.\.venv-cpu\Scripts\python.exe -B -m cpu_gui.deepseek_smoke
```

The repository preserves the upstream history. `upstream` is read-only in practice (push URL disabled); only the new repository is pushed. Source provenance and final test evidence are recorded in the checkpoint and `CPU_GUI_TEST_RESULTS.md`.

## Additional still-image rungs — 2026-12-16

The standalone GUI now has four additional choices:
- **Your image**: import PNG/JPEG/WebP in the GUI and animate it with CPU pan/zoom.
- **Grok / ImageBot inbox**: read an explicitly selected existing still from `cpu_workspace/inbox/imagebot/`. This is a file bridge, not browser-extension automation.
- **Koda inbox**: read an explicitly selected existing still from `cpu_workspace/inbox/koda/`. No messages, generation requests or coordination are sent to Koda. The producer may place files here independently; this app never deletes or moves them.
- **Grok official API**: optional remote still generation followed by local CPU pan/zoom. Requires `XAI_API_KEY` in the standalone server environment. Disabled in the dropdown when missing. This uses paid xAI API credits, not a Grok browser subscription/free allowance. Each job requires the paid-image checkbox, requests exactly one image, and records an attempt before calling. Failure/resume never automatically purchases another image. A new job explicitly authorizes a new attempt. No Grok credentials were found/configured or live calls made during this implementation.

DeepSeek interprets camera movement for these rungs (zoom in/out or pan left/right), and writes a still prompt for Grok. It does not see imported images or guarantee semantic fit. These are moving-camera stills, not animated limbs or generated video. Grok remote generation is explicitly identified; **all local rendering remains CPU-only**, using FFmpeg/libx264, without a local diffusion model.

Inputs are normalized raster images, bounded by 16 MiB / 24 megapixels, snapshotted into the selected job. Provider filename and SHA256 are saved in `source_receipt.json`, exposed in the API. No arbitrary URL or path is accepted; no image-bot SDK or signed-in browser is driven. Resume uses the snapshotted/generated image. Inbox files stay in place.

API additions: `GET /api/assets` lists the three inboxes; `POST /api/assets` accepts JSON `{provider: "local|imagebot|koda", data: "<base64 raster bytes>"}` and returns a generated safe filename. Image jobs pass `engine: "image|imagebot|koda"` and `asset: "<filename>"`; Grok jobs pass `engine: "grok"` and `confirm_paid_image: true`.

The official API contract was checked against https://docs.grok.com/developers/model-capabilities/images/generation (POST https://api.x.ai/v1/images/generations, grok-imagine-image-2.0, n=1, response_format=b64_json). Remote generation remains unverified without credentials. The original Studio's provider-neutral cloud rung was inspected read-only; it has no wired ImageBot/Koda adapters. See `CPU_RUNG_REVIEW.md`.

Tests: `python -B -m unittest cpu_gui.test_app cpu_gui.test_deepseek cpu_gui.test_image_rungs -v`; offline actual-encoding smoke: `python -B -m cpu_gui.image_smoke`. The Grok smoke response and inbox assets are explicitly labeled test fixtures, not provider-generated media.
