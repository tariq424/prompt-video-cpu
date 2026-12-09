# CPU Prompt Studio

An independent fork of Video Studio with a new, local prompt-to-video app. **Open http://127.0.0.1:42096.** Run `start-prompt-cpu.ps1`; do not use the inherited Studio launchers.

## What it does

Enter a prompt, select a CPU renderer, and make a 3–12 second visual clip. The GUI includes size/frame-rate controls, a single-worker queue, persistent job history, logs, video playback/download, saved plans and resume for interrupted/failed jobs. No source video, narration generation or external generation service is called.

Dropdown:

- **STAGE · 3D scene:** inherited Three.js/Atlas STAGE runtime and its scene template. Headless Chrome is forced to SwiftShader and the renderer identity is checked on every job. A room adapter builds actual tiled floors/walls and optional requested columns, doorway/window. The driver probe must pass before STAGE appears.
- **Motion graphics · charts & slides:** inherited `app/studio/charts.py`, with explicit prompt numbers preserved, timed slides and CPU FFmpeg encoding.
- **Headline card:** the inherited chart/card renderer and CPU FFmpeg.

GPU-only engines such as WanGP/diffusion, Unreal and local learned 3D/depth models are not offered. Other inherited rungs without a verified isolated CPU adapter are also not offered; this is an explicit allowlist, not the old automatic fallback ladder.

## Prompt planning and limits

The default planner is deliberately **offline and vocabulary based**, not an LLM. It recognizes rooms/temples and the subjects listed in the GUI. Unknown STAGE subjects fail clearly instead of becoming unrelated props. It does not understand arbitrary natural-language geometry or all animation instructions. Motion graphics splits sentences into slides or uses supplied `Label: number` pairs for a chart. There are no API keys, external model credits, hidden paid calls or generated narration. Video is silent.

Examples:

```text
A stone temple room with a tiled floor, columns and a doorway. Warm light. Dolly camera.
A globe rotates beside a phone. Model look. Orbit camera.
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

`cpu_gui/server.py` is a new Flask app, independent of the inherited Studio application. `planner.py` validates requests and creates a deterministic scene plan. `core.py` calls only the inherited standalone chart module or the isolated STAGE adapter, verifies outputs, and saves job state. `render_cpu.mjs` adapts the existing STAGE capture approach with mandatory SwiftShader flags and CPU `libx264` encoding. The old pipeline/config, GPU lock, models, queues, profiles, credentials and services are never loaded. All generated data stay in ignored `cpu_workspace/`.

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
.\.venv-cpu\Scripts\python.exe -B -m unittest cpu_gui.test_app -v
# With this GUI running on 42096; generates new local example jobs:
.\.venv-cpu\Scripts\python.exe -B -m cpu_gui.smoke
```

The repository preserves the upstream history. `upstream` is read-only in practice (push URL disabled); only the new repository is pushed. Source provenance and final test evidence are recorded in the checkpoint and `CPU_GUI_TEST_RESULTS.md`.
