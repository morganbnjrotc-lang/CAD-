# Working with AI agents in this repository

These instructions apply to any AI assistant working here (Claude Code or others). They
replace FreeCAD's upstream agent policy, which is kept as [AGENTS.FreeCAD.md](AGENTS.FreeCAD.md)
and applies **only** when preparing a change to send back to the FreeCAD project.

## What this project is

A fork of FreeCAD that becomes a fast, fully local, lightweight CAD/CAM app with a much
cleaner, single-environment UI. Read these before starting work:

| File | What it tells you |
|---|---|
| [README.md](README.md) | Goals, principles, feature roadmap and the gap analysis against FreeCAD |
| [docs/PLAN.md](docs/PLAN.md) | Phases, system architecture, TDD rules, performance budgets |
| [docs/CORE_PATCHES.md](docs/CORE_PATCHES.md) | Every change we have made to upstream FreeCAD files |

Check which phase is current in `docs/PLAN.md` and stay inside it unless the user says otherwise.

## Architecture rules

Our code lives in **`src/Mod/Studio`** (working codename). Layers, top to bottom:

| Layer | Location | May use | Must not use |
|---|---|---|---|
| Shell (Qt widgets) | `src/Mod/Studio/Gui/` | view-models, FreeCAD Gui | domain logic |
| View-models | `studio/viewmodels/` | interaction, services | Qt widgets |
| Interaction (tools, keymap, navigation) | `studio/interaction/` | services, abstract view/preview interfaces | Qt widgets |
| Domain services | `studio/services/` | FreeCAD App/Part/… APIs | Qt, Gui, views |
| Kernel | FreeCAD `src/Base`, `src/App`, `src/Mod/*` | — | anything in Studio |

- Dependencies point **down only**. If a lower layer needs something from a higher one, add an
  interface in the lower layer and implement it above.
- Put new behavior in Studio. Touch FreeCAD files only when there is no extension point
  (`WorkbenchManipulator`, command registration, navigation-style registration, preference
  pages, overlays), and record each such edit in `docs/CORE_PATCHES.md`.
- When editing FreeCAD core code, follow FreeCAD's engineering guides in
  [contrib/guidelines](contrib/guidelines/README.md), especially
  [architecture](contrib/guidelines/architecture.md) and
  [documents and geometry](contrib/guidelines/documents-and-geometry.md).
- Python first. Use C++ for hot paths (navigation, CAM simulation, rendering) or when profiling shows it's needed.
- Product code makes **no network calls** except explicit, user-started actions (update check,
  part download). No telemetry.
- Significant design decisions get an ADR in `docs/adr/`.

## Test-driven development (required)

1. **Red:** write the test first, run it, and confirm it fails *for the expected reason*. Show the user the failure.
2. **Green:** write the minimum code to pass.
3. **Refactor** with tests green.

- Domain services and view-models are tested **headless** (`FreeCADCmd -t ...`); interaction
  logic with synthetic events; widgets with QTest smoke tests; visuals with reviewed baselines in `tests/visual`.
- Never weaken a test to get it passing: no loosened tolerances, skipped cases, deleted
  assertions or regenerated snapshots without telling the user why the old expectation was wrong.
- Pre-existing upstream failures are listed in `docs/BASELINE.md`. Don't count them as ours; don't count new failures as theirs.
- Report what actually ran. Compiling is not testing, and reading the source doesn't prove the code works.
- The full definition of done is in `docs/PLAN.md` §1.1. A human must try the feature in the running app before it counts as done.

## Build and test

Environment: Windows 11, repo at `C:\dev\CAD` (the toolchain breaks on paths with spaces, so
never build from under `C:\Users\Blaine Morgan`). Smart App Control is off so unsigned builds can
load. 16 GB RAM: keep `CMAKE_BUILD_PARALLEL_LEVEL` at 6 or below.

```powershell
pixi run configure            # CMake configure (RelWithDebInfo, Ninja) -> build/relWithDebInfo
pixi run build                # compile
pixi run test                 # ctest (C++ suites)
pixi run freecad              # install and launch
# Slim build (only the modules we ship, ADR 0006) in build/slim; runs from the build tree:
pixi run configure-slim; pixi run build-slim; pixi run freecad-slim
# Headless suites in a throwaway profile with a per-test hang watchdog:
pixi run python tools/test/run_headless_suites.py TestStudioApp
pixi run python tools/test/run_headless_suites.py --exclude TestCAMApp   # everything but CAM (~3 min)
# GUI suite, same isolation (never run a bare `FreeCAD.exe -t`: see below):
pixi run python tools/test/run_gui_suites.py TestStudioGui
# GUI tests that load Part Design run in their own session (TestStudioGui needs it not loaded); they take
# over the default 600 s, so give the time CI gives:
pixi run python tools/test/run_gui_suites.py TestStudioModelingGui --timeout 1080
# Studio's screens against their reviewed pictures (tests/visual/baselines/studio); --update after an
# intended change, then review every changed picture:
pixi run python tools/test/run_visual.py [--update]
# End-to-end: launch the real app on a brand-new profile and check what a new user sees:
pixi run python tools/test/startup_smoke.py
# Command catalog (ADR 0007): regenerate after an upstream merge changes commands; CI runs --check:
pixi run python tools/studio/generate_command_catalog.py [--check]
# Repo checks (CI workflow rules; no build needed):
pixi run python -m unittest discover -s tools/repo_tests -v
# Benchmarks (on a quiet machine: not during a build, a test run or other heavy apps).
# Budgets are checked on the slim Release build (what we ship): pixi run configure-slim-release;
# pixi run build-slim-release, then pass --exe build/slim-release/bin/FreeCAD.exe.
# RelWithDebInfo builds start ~0.3 s slower and use ~190 MB more because of their debug symbols.
pixi run python tools/bench/bench_startup.py --runs 6   # startup and memory
pixi run python tools/bench/bench_open.py --runs 6      # open the reference files (STEP + native)
pixi run python tools/bench/profile_startup.py --runs 6 # where startup time goes, by phase and module
```

The test tools take `--build-dir build/release` (or `--exe` for `run_headless_suites.py`) to test
another build. CI ([`.github/workflows/studio-ci.yml`](.github/workflows/studio-ci.yml), [ADR 0005](docs/adr/0005-own-ci-workflow.md))
builds the slim Release (`configure-slim-release`, `build/slim-release`) on Windows and runs the same
commands. Upstream FreeCAD's workflows were removed on purpose.

PowerShell 5.1 strips double quotes inside arguments passed to programs, so `FreeCADCmd -c "..."` code
that contains quotes breaks. Put the code in a `.py` file and pass the file instead.

Gotchas found the hard way (details in `docs/BASELINE.md` and ADRs 0004–0005):

- FreeCAD **silently ignores** `FREECAD_USER_HOME/DATA/TEMP` unless the folders already exist. Without
  isolation, test runs read and write the developer's real profile.
- The full CAM suite hangs on Windows if run in one process (port exhaustion from `asyncio.run()` in
  the CAM asset manager). Run CAM in batches.
- Never run a benchmark and a test run at the same time: they compete for CPU and, without
  isolation, for FreeCAD's lock files. Check the machine is quiet first; a busy background app
  made startup measure 13 s instead of 3 s.
- Python wrappers of FreeCAD's own widgets (from `findChild`/`findChildren`) can make FreeCAD abort at
  exit, randomly: its model tree's, its panel manager's, anything looked up while a document is open.
  Reach FreeCAD widgets from C++ (`StudioGui`) instead; Python keeps only the main window and the Model
  panel. Judge a fix by crash counts over 16+ runs, not one clean run (`docs/BASELINE.md`).
- A bare `FreeCAD.exe -t ...` uses the real profile. If the dev build's profile folder doesn't exist but an
  older FreeCAD's does, a modal "Welcome to FreeCAD" migration dialog appears and the tests hang
  behind it forever. Use `tools/test/run_gui_suites.py`.

Run the narrowest suite that covers your change while iterating, then the Studio suites before
committing. Use `pixi run <cmd>` so the right Python, Qt and compilers are on PATH.

## Git and GitHub

- `origin` = our repo (`morganbnjrotc-lang/CAD-`). `upstream` = FreeCAD. **Never push to
  upstream, and never open, comment on or react to FreeCAD's issues or PRs.**
- Commit and push only when the user asks or has already approved it for the current task. Keep commits small and focused.
- Write clear commit messages (imperative summary line, body explains why). AI-assisted
  commits end with a `Co-Authored-By:` trailer naming the model.
- Upstream merges happen on a branch, get a full test run, and then merge to `main`: follow
  [docs/UPSTREAM_MERGE.md](docs/UPSTREAM_MERGE.md). Don't rebase or rewrite published history.
- Very large pushes over SSH can drop. Push in batches of about 200 commits if that happens.

## Keep docs current

When scope, phase status or architecture changes, update `README.md` / `docs/PLAN.md` in the same
change. Log core edits in `docs/CORE_PATCHES.md`.
