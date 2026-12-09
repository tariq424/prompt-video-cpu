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
