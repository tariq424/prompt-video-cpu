# CPU Prompt Studio isolation

Work only in this repository. Do not change, restart, kill, install into or write jobs/settings/profiles to any pre-existing Video Studio / video-flow / Newsroom / publisher service or checkout.

The active product in this fork is `cpu_gui/`, launched with `start-prompt-cpu.ps1`, pinned to `127.0.0.1:42096`. Inherited root Studio/Pinokio launchers are reference history, not the launcher for this application.

Read `CPU_GUI_README.md`, `CPU_GUI_CHECKPOINT.md` and `CPU_GUI_TEST_RESULTS.md` before continuing. Keep generated files under ignored `cpu_workspace/`. Only explicitly allowlisted, verified CPU adapters may appear in the dropdown. Never silently fall back to a hardware GPU or an external model/generation service. The offline prompt planner has a defined vocabulary; do not claim arbitrary AI scene understanding.

Commit checkpoints on branch `cpu-prompt-gui` and push only `origin` (`tariq424/prompt-video-cpu`); upstream push is disabled. Source uncommitted changes were intentionally not copied.
