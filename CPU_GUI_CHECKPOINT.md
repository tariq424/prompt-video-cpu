# CPU Prompt Studio — checkpoint

## Scope
Create a separate prompt-to-video GUI; do not fix/deploy the existing Studio. All runtime writes stay in this fork. No existing service is stopped or restarted. User approved 2026-12-09.

## Isolation
- Local fork: `F:\code\prompt-video-cpu`, branch `cpu-prompt-gui`.
- Source committed snapshot: video-studio-test `a0a8f625d9a3a44bdc99edc1b97f9cdfc280c86f`.
- Source has unrelated uncommitted changes. They were not copied, modified or committed.
- Intended pinned GUI: `127.0.0.1:42096` (free at initial check). Fail clearly on conflict, never stop its holder or choose another port silently.
- Reuse STAGE's own Three.js kit and chart/card renderer through isolated adapters. Do not import the original job pipeline/config/GPU lock or use its settings, jobs, login profiles, queues or API endpoints.

## Progress
1. Independent clone created, upstream push disabled.
2. New GUI/backend, offline planner, STAGE software adapter, room template, inherited chart/card adapters, queue/history/resume, tests and launcher implemented.
3. STAGE probe VERIFIED: `ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver)`. No hardware fallback.
4. Ten unit/API tests passed. Actual STAGE room and globe/phone renders passed at 640×360, 12 fps, 3 seconds/36 frames. Graph/card verification caught an intentional opening black fade; removed the initial fade so the opening frame is visible. Tests are being rerun.
5. GUI opened at 42096 and a job submitted through its actual form. Only this new app has been restarted to load changes; no pre-existing service was restarted/stopped.
6. Source checkout advanced externally to `bff44a6` during implementation; this fork remains based on the original `a0a8f62` snapshot. Source uncommitted paths are unchanged by this work.
7. COMPLETE: 11 unit/API tests and all five actual renderer paths passed. See CPU_GUI_TEST_RESULTS.md for evidence and job IDs. Saved failed development jobs were resumed successfully; 13 jobs are now done.
8. Fork-only fixes from testing: initial/boundary black fades removed, fresh private Chrome profiles per render, transient GUI fetch error clears on reconnect, overly long title/slide prompts rejected rather than cropped.
9. Private repo created and checkpoint commits pushed: https://github.com/tariq424/prompt-video-cpu, branch cpu-prompt-gui. Original upstream push remains disabled. Inherited MCP config is disabled only in this new fork.
10. Final GUI running detached/hidden on 42096. Read cpu_workspace/server.json for current PID and server.stdout.log/server.stderr.log for logs. No existing Studio or other service was restarted.

## Resume
Read this file first, then CPU_GUI_README.md and `cpu_workspace/workflow.log` when present. Run only `start-prompt-cpu.ps1`; inherited launchers belong to the old application and are not used by this fork's GUI.

## DeepSeek upgrade / standalone boundary — 2026-12-09

- User explicitly authorized DeepSeek prompt interpretation; renderer must remain CPU-only.
- This is not a frozen Studio project. No Koda/Muse coordination messages are authorized or sent.
- Chat renamed "CPU Prompt Studio — Standalone DeepSeek / CPU Renderer" and moved to its own sidebar section "Standalone — CPU Prompt Studio". This is sidebar organization; the standalone repository remains at F:\code\prompt-video-cpu.
- DeepSeek credential is read-only from the OS vault (or DEEPSEEK_API_KEY), never from the existing Studio's settings.
- `deepseek.py` produces bounded validated JSON scene graphs. `scenegraph.js` composes novel subjects from primitives; no generated code or external assets execute. Subject vocabulary is no longer fixed. Geometry/animation vocabulary stays bounded for safe, predictable CPU rendering.
- Planning is queued and checkpointed; one repair maximum, usage receipts retained. Render resumes reuse completed plans. No silent offline or GPU fallback.
- 21 offline tests passed. Actual DeepSeek + CPU tests passed: robot 5186a22f7b14, capybara 829502abed55, graphics cbeb6532fc86. Each video is 3 seconds / 36 frames / 640×360, full decode and frame checks passed; both STAGE jobs verify SwiftShader.
- Initial live validation exposed cycles=0 on static groups: now accepted for static groups, still rejected for oscillating animations. Earlier failed jobs and raw API receipts are retained as evidence.
- New GUI restarted on 42096 with DeepSeek ready. Existing Studio code/services untouched. Final default-planner HTTP job cf3e0fce1760 also passed; robot/capybara video tabs opened and both players verified (duration=3, readyState=4, no error). Results recorded in CPU_GUI_TEST_RESULTS.md. Final commit/push follows.

## Additional image rungs checkpoint — 2026-12-16
Implemented image_rungs.py, provider inbox/import API/UI, official Grok one-call adapter with paid confirmation and missing-key gate, DeepSeek camera-motion schema, fixture/live-HTTP tests. 27 tests and four CPU fixture videos passed; live DeepSeek image job baad97a29bb6 passed. Grok generation is not live-tested/configured. Koda/ImageBot are passive file bridges only, no messages. Existing Studio reviewed read-only; see CPU_RUNG_REVIEW.md and CPU_GUI_TEST_RESULTS.md. Standalone GUI up on 42096. Continue only in this repo.
