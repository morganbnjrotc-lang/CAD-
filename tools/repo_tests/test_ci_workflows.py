# SPDX-License-Identifier: LGPL-2.1-or-later
"""Checks on this fork's GitHub automation. No FreeCAD build needed.

Run from the repo root:
    pixi run python -m unittest discover -s tools/repo_tests -v

Why: upstream FreeCAD's workflows and Dependabot config ran on every push to this repo, testing
FreeCAD instead of our code. We replaced them with our own workflow (ADR 0005). An upstream
merge can bring them back; these tests catch that before the merge lands.
"""

import re
import unittest
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
WORKFLOWS = REPO / ".github" / "workflows"
OUR_WORKFLOWS = {"studio-ci.yml"}
# owner/repo[/path]@<full 40-char commit SHA>: a tag can be moved to point at other code, a SHA can't.
PINNED = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$")


def load_workflow(name: str) -> dict:
    with open(WORKFLOWS / name, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    # YAML 1.1 reads the bare key `on` as the boolean True.
    if True in data:
        data["on"] = data.pop(True)
    return data


def run_commands(job: dict) -> str:
    return "\n".join(step.get("run", "") for step in job.get("steps", []))


class WorkflowSetTest(unittest.TestCase):
    def test_only_our_workflows_exist(self):
        found = {p.name for p in WORKFLOWS.iterdir() if p.suffix in (".yml", ".yaml")}
        self.assertEqual(
            sorted(found - OUR_WORKFLOWS),
            [],
            "upstream workflows run on our pushes; delete them (see docs/CORE_PATCHES.md)",
        )
        self.assertEqual(sorted(OUR_WORKFLOWS - found), [], "our workflow file is missing")

    def test_no_upstream_dependabot_config(self):
        self.assertFalse(
            (REPO / ".github" / "dependabot.yml").exists(),
            "upstream's Dependabot config opens daily PRs against FreeCAD's dependencies on our repo",
        )


class StudioCITest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.wf = load_workflow("studio-ci.yml")
        cls.jobs = cls.wf["jobs"]

    def test_triggers(self):
        on = self.wf["on"]
        self.assertIn("main", on["push"]["branches"])
        for trigger in ("pull_request", "workflow_dispatch", "schedule"):
            self.assertIn(trigger, on)

    def test_token_is_read_only_by_default(self):
        self.assertEqual(self.wf["permissions"], {"contents": "read"})

    def test_every_job_has_a_timeout(self):
        # GitHub's default is 6 hours; a hung FreeCAD test would burn all of it.
        for name, job in self.jobs.items():
            with self.subTest(job=name):
                self.assertIn("timeout-minutes", job)

    def test_actions_are_pinned_to_commit_shas(self):
        for name, job in self.jobs.items():
            for step in job.get("steps", []):
                uses = step.get("uses")
                if uses and not uses.startswith("./"):
                    with self.subTest(job=name, uses=uses):
                        self.assertRegex(uses, PINNED)

    def test_windows_build_runs_studio_checks(self):
        windows = [job for job in self.jobs.values() if str(job.get("runs-on", "")).startswith("windows")]
        self.assertEqual(len(windows), 1, "expected exactly one Windows build job")
        commands = run_commands(windows[0])
        # CI tests what we ship: the slim build (ADR 0006), not upstream's full module set.
        self.assertIn("pixi run configure-slim-release", commands)
        self.assertIn("pixi run build-slim-release", commands)
        for line in commands.splitlines():
            if "--build-dir" in line or "--exe" in line:
                with self.subTest(line=line):
                    self.assertIn("build/slim-release", line)
        self.assertRegex(commands, r"run_headless_suites\.py .*TestStudioApp")
        # Through the isolating runner: a bare `FreeCAD.exe -t` uses the real profile and can
        # stop at the first-run settings-migration dialog, hanging until the job times out.
        self.assertRegex(commands, r"run_gui_suites\.py .*TestStudioGui")
        # GUI tests that load Part Design run in a FreeCAD session of their own: TestStudioGui checks
        # that workbenches load without switching, which needs them not loaded yet (PLAN 3.5).
        self.assertRegex(commands, r"run_gui_suites\.py TestStudioModelingGui .*--build-dir build/slim-release")
        self.assertNotRegex(commands, r"run_gui_suites\.py[^\n]*TestStudioGui[^\n]*TestStudioModelingGui")
        # The drag and hover tests again on a 125 % screen, as the user's: above 100 % the widgets' pixels and the 3D
        # view's differ, and a slow drag became FreeCAD's box selection only there (2026-12-05).
        self.assertRegex(commands, r"run_gui_suites\.py TestStudioScaledGui --scale 1\.25 .*--build-dir build/slim-release")
        # ... on a screen of a usual size: the runner's 1024 x 768 at 125 % left a 553 x 410 view, too small for the drag
        # tests' parts to stay clear of the navigation cube and the Tasks panel (2026-12-06). Set after the visual
        # baselines, which are pictures at the runner's own size.
        self.assertIn("Set-DisplayResolution -Width 1920 -Height 1080", commands)
        self.assertLess(commands.index("run_visual.py"), commands.index("Set-DisplayResolution"))
        self.assertLess(commands.index("Set-DisplayResolution"), commands.index("TestStudioScaledGui"))
        self.assertNotRegex(commands, r"FreeCAD\.exe.* -t ")
        self.assertIn("startup_smoke.py", commands)
        # The runner has no graphics card, only Windows' OpenGL 1.1, with which FreeCAD's 3D view
        # crashes drawing: Qt's Mesa renderer goes next to FreeCAD.exe as opengl32.dll (found first)
        # before any GUI step. (FreeCAD's own "UseSoftwareOpenGL" preference has no effect on Windows.)
        self.assertIn("opengl32sw.dll build/slim-release/bin/opengl32.dll", commands)
        self.assertLess(commands.index("opengl32.dll"), commands.index("run_gui_suites.py"))
        # Studio's screens against their reviewed pictures (PLAN 2.10): an upstream merge or a
        # change that alters the look fails here.
        self.assertRegex(commands, r"run_visual\.py .*--build-dir build/slim-release")
        self.assertNotRegex(commands, r"run_visual\.py .*--update")
        # One pass of the reference-file benchmark: it fails if any reference file opens
        # incompletely in the build we ship (the timings on a shared runner aren't used).
        self.assertRegex(commands, r"bench_open\.py .*--runs 1")
        # The command catalog (ADR 0007) must match the build: an upstream merge that renames,
        # removes or adds a command fails here instead of breaking a toolbar button silently.
        self.assertRegex(commands, r"generate_command_catalog\.py .*--check")

    def test_these_repo_checks_run_in_ci(self):
        commands = "\n".join(run_commands(job) for job in self.jobs.values())
        self.assertIn("tools/repo_tests", commands)


if __name__ == "__main__":
    unittest.main()
