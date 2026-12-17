# CPU Prompt Studio — verification, 2026-12-09

## Outcome

GUI running on **http://127.0.0.1:42096**, localhost only. Separate repository: `https://github.com/tariq424/prompt-video-cpu` (private), branch `cpu-prompt-gui`. Local root: `F:\code\prompt-video-cpu`.

## Verified CPU rendering

STAGE reported:

```text
ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver)
```

Software driver is checked on every STAGE render; non-SwiftShader output is rejected. Chrome uses `--disable-gpu`, `--use-gl=angle`, `--use-angle=swiftshader`, `--enable-unsafe-swiftshader`, and disabled WebGPU/hardware video decode. SwiftShader's Vulkan name denotes its software implementation. Encoding uses CPU `libx264`, three threads, no NVENC/AMF/QSV. No inference service, GPU framework, cloud generation or model API is used.

## Automated/API tests

**11 passed**, `python -B -m unittest cpu_gui.test_app -v`. Covers:

- Renderer allowlist and GPU-only/unknown engine rejection.
- Software-unavailable STAGE is both hidden by the frontend and rejected by the API.
- Bounded duration, fps and dimensions; invalid input/JSON, paths, Host and Origin rejected.
- Prompt, plan and state persisted before work starts; unverified video is not served.
- Restart changes queued/running jobs to interrupted without silently launching them.
- Explicit resume preserves the original plan; duplicate resume rejected.
- Only requested room props appear in the deterministic plan; unsupported subjects rejected.
- Supplied chart numbers preserved; long titles/slides rejected rather than silently cropped.

Full final log: `cpu_workspace/unit_tests_final.log`.

## Actual end-to-end render matrix

All **five passed** through the real HTTP API, queue, renderer, encoder and verification. Each is 3.00 seconds, 640×360, 12 fps, 36 frames, H.264. Verification includes ffprobe duration/dimensions/frame count, nonblank sampled frames, full FFmpeg decode; STAGE also requires visible motion.

| Adapter path | Verified job |
|---|---|
| STAGE room: stone tiled floor, walls, requested columns and doorway, moving camera | `0d2c75aa5f2d` |
| Inherited STAGE scene: globe and phone, orbit | `9a63b3ca507f` |
| Motion graphics: explicit bar-chart values | `0c3fdff7ba87` |
| Motion graphics: two timed sentence slides | `f6bf2eb9ee61` |
| Headline card | `1acb725fe0a0` |

Evidence: `cpu_workspace/smoke_results.json`, `smoke_verified.log`, and each job's `plan.json`, `renderer.json` (STAGE), `verification.json`, previews, frames and `video.mp4`.

## GUI and operations

- Opened the new GUI in the in-app browser without taking the Windows mouse/keyboard.
- Dropdown contains STAGE, Motion graphics and Headline card only.
- Submitted a card through the actual form (`66cca11c36b0`); verified its completed preview and download link.
- Selected the completed STAGE room job; verified the on-page CPU render log, completion badge and job-specific MP4 link.
- Fixed first/boundary black frames caught by frame QA. Prior failed chart/card/slide jobs were resumed successfully; all 13 saved development/test jobs finished successfully.
- Repeatedly restarted only this newly created app; history survived.
- Restart test exposed stale Chrome DevToolsActivePort reuse. Adapter now creates a new private profile each run while frame checkpoints remain in the job folder.
- Attempting a second app on occupied port 42096 fails clearly before rendering or touching its holder. Existing app health remains reachable.
- Invoking `start-prompt-cpu.ps1` from `C:\Windows\System32` finds the correct project/Python and reaches the expected pinned-port conflict, proving independence from current working directory.
- Final server launched hidden/detached with its own stdout/stderr logs under `cpu_workspace/`. No OS service or startup task was installed.

## Boundaries

This verifies a usable CPU GUI and defined renderer adapters. It does not verify arbitrary AI interpretation of natural-language scenes. Planner is offline and vocabulary based, clips are silent and 3–12 seconds. No external API/model calls are made. Other inherited rungs without an independently tested CPU adapter are excluded rather than advertised as working.

Source checkout and pre-existing services were not modified or stopped by this work. The source branch advanced independently while this fork was being built; the fork retains its original committed base `a0a8f625d9a3a44bdc99edc1b97f9cdfc280c86f` and the source's uncommitted files were left in place. Old MCP registrations are disabled only in the new fork.

## DeepSeek upgrade — 2026-12-09

This is a standalone project, outside frozen Studio work. No Koda/Muse messages were sent. Chat was renamed and placed in its own **Standalone — CPU Prompt Studio** sidebar section; repository stays at `F:\code\prompt-video-cpu`.

- **21 offline tests passed** (old 11 plus 10 DeepSeek tests): open subject scene graphs; rejection of executable/runtime-override fields, invalid shapes, excessive/nonfinite geometry, cycles and missing parents; invented chart values; bounded one-repair behavior; missing credentials; planning failures checkpointed with no render or silent offline fallback.
- Regression from actual API output: `cycles=0` is valid for static groups and is now accepted; active oscillating groups still require positive cycles.
- **Three live DeepSeek Flash + CPU renders passed:**

| Case | Job | Video |
|---|---|---|
| Waving orange robot beside blue teapot | `5186a22f7b14` | 3s, 640×360, 36 frames |
| Walking stylized capybara beside mushrooms | `829502abed55` | 3s, 640×360, 36 frames |
| Reusable-bottle explanatory graphics | `cbeb6532fc86` | 3s, 640×360, 36 frames |

Both 3D jobs report the verified SwiftShader software driver and `hardware_gpu: false`. Each passed full FFmpeg decode, frame count/dimensions/duration and nonblank samples; 3D jobs also passed visible-motion checks. Keyframes were inspected visually. These are simple primitive illustrations, not photorealistic characters or physically accurate gait.

- Default-planner HTTP queue test `cf3e0fce1760` completed through the restarted GUI/API, with its saved plan identifying DeepSeek and its token-usage receipt. POST did not require a keyword subject or explicit planner override.
- New GUI restarted on pinned 42096, reports DeepSeek ready, and remains CPU-only. Only the fork's verified own PID was stopped; no existing Studio service was inspected, stopped or modified for this upgrade.
- Robot and capybara were opened in separate video tabs. Each browser player reports duration 3, readyState 4 and no playback error. No Windows mouse/keyboard takeover was used.
- Logs/receipts: `cpu_workspace/deepseek_unit_tests_final.log`, `deepseek_smoke_final.log`, `deepseek_smoke_results.json`; each job retains raw API responses (no keys), accepted scene graph, renderer proof, previews, verification and MP4.

DeepSeek interpretation uses API credits; rendering remains local CPU. Prompts now map to data-only composite scenes instead of a fixed subject list. The old offline planner is opt-in via API; no paid/model call is hidden behind it.

## Additional still-image rungs — 2026-12-16
- Read-only review of upstream cloudgen.py, ladder.py, graphics.py and WORKFLOW_HANDOFF.md: no wired Grok/ImageBot/Koda adapter. Findings in CPU_RUNG_REVIEW.md. Existing Studio service/code left untouched.
- Added local image import, Grok/ImageBot inbox, Koda inbox and optional official Grok API still + CPU camera-motion rungs. Data-only DeepSeek planning selects pan/zoom. All local video encoding uses CPU libx264. No bot messages, signed-in browser automation or local learned image generation.
- 27 offline tests PASS. Four real FFmpeg smoke clips PASS: image cfdd05f50a01 (zoom in), imagebot c51fc49b45f5 (zoom out), koda b7838351aeb5 (pan left), simulated Grok efa8eb637849 (pan right). Each 3s / 640x360 / 36 frames, nonblank and changing samples, full decode. These are geometric test images, not real bot outputs.
- Actual HTTP default DeepSeek image job baad97a29bb6 PASS, camera pan right, saved plan and usage receipt. Verified result visible in GUI. No live Grok call: XAI_API_KEY missing, disabled choice reports why. Fixture transport tests cover one request, image decoding/receipt and no retry after an uncertain failure.
- Source image copied at submission, provenance saved; subsequent producer changes do not alter saved job. Traversal/invalid images rejected. Direct bot retrieval remains unconfigured; current handoff is file inbox/import only.
- Restarted only this standalone app on 42096 (it was offline at start of service verification). GUI shows added options, Koda inbox list and completed DeepSeek image result. No Koda/Muse messages exchanged.
- Evidence: cpu_workspace/image_rung_tests.log, image_smoke.log, image_smoke_results.json, and per-job source_receipt.json/verification.json/log.txt.
