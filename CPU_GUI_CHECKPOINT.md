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
2. STAGE original launcher uses GPU flags. Software-only Chrome adapter and a renderer identity check are required before exposing it.
3. Next: implement CPU adapters + GUI, run actual renders for each dropdown option, verify software renderer, API/UI and restart recovery, commit checkpoints and publish the separate private repository.

## Resume
Read this file first, then CPU_GUI_README.md and `cpu_workspace/workflow.log` when present. Run only `start-prompt-cpu.ps1`; inherited launchers belong to the old application and are not used by this fork's GUI.
