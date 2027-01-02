# SPDX-License-Identifier: LGPL-2.1-or-later
"""Run FreeCAD GUI test suites (`FreeCAD.exe -t`) in an isolated profile, with an overall timeout.

Usage (from the repo root):
    pixi run python tools/test/run_gui_suites.py                          # TestStudioGui
    pixi run python tools/test/run_gui_suites.py TestStudioGui --build-dir build/release

Why not just `FreeCAD.exe -t TestStudioGui`?
  * Isolation: a bare run uses the real profile. When the dev build's profile folder doesn't exist
    yet but an older FreeCAD's does (e.g. an installed FreeCAD 1.1), FreeCAD opens the modal
    "Welcome to FreeCAD" settings-migration dialog and the tests wait forever behind it.
    FreeCAD skips that dialog when FREECAD_USER_HOME/DATA/TEMP are set, which also keeps the run
    from reading or changing the developer's settings.
  * Hang protection: if the app hasn't exited after --timeout seconds it is killed and the run fails.
  * Background warm-up off (docs/adr/0007): it would load workbenches while tests run, and tests
    that check their workbench isn't loaded yet would fail depending on timing.

Output goes to stdout and to build/test-logs/<suites>.log. Exit code 0 only if every test passed
and FreeCAD shut down without crashing (see `verdict`).
"""

import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(REPO / "tools" / "bench"))
from benchlib import make_profile  # noqa: E402  (shared throwaway profile)

SETTINGS = {
    "BaseApp/Preferences/Mod/Studio/Commands/WarmUp": False,
    # FreeCAD's notification popup takes a mouse press for itself when the real pointer happens to rest on it
    # (NotificationLabel::eventFilter: underMouse()): a test's click right after a message (FreeCAD's "Could not
    # find reference to 3D View camera" as a document closes) then did nothing, depending on where the pointer was.
    "BaseApp/Preferences/NotificationArea/NonIntrusiveNotificationsEnabled": False,
}
# What FreeCAD (Base/SystemHandler.cpp) and Python print when the process crashes.
CRASH_MESSAGES = ("Abnormal program termination", "Illegal storage access", "Fatal Python error")
# unittest's count of what ran: missing when a suite didn't load (its traceback printed, FreeCAD exiting 0)
RAN = re.compile(r"^Ran ([1-9]\d*) tests? in ", re.MULTILINE)


def log_name(suites: list[str]) -> str:
    """The run's log name: the suites joined, or with many modules the first and how many more (24 modules' names
    joined made a path past Windows' 260 characters, and the log couldn't be written)."""
    joined = "+".join(suites)
    return joined if len(joined) <= 80 else f"{suites[0]}+{len(suites) - 1}-more"


def verdict(output: str, code: int) -> int:
    """The run's exit code. A crash after the last test, while FreeCAD shuts down, sometimes left
    exit code 0, so FreeCAD's own crash messages count too; and a run where no test ran (a suite
    that didn't load) fails."""
    if code == 0 and any(message in output for message in CRASH_MESSAGES):
        return 134
    if code == 0 and not RAN.search(output):
        return 1
    return code


def last_stacks(text: str) -> str:
    """Of the stacks written every 4 minutes (StudioTests/gui/stacks.py), the last: where the app was."""
    start = text.rfind("Timeout (")
    return f"\nWhere it was, at most 4 minutes before:\n{text[start:]}" if start >= 0 else ""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("suites", nargs="*", default=["TestStudioGui"], help="GUI test module names")
    parser.add_argument("--build-dir", type=Path, default=REPO / "build/relWithDebInfo")
    parser.add_argument("--timeout", type=int, default=600, help="seconds allowed for the whole run")
    parser.add_argument("--scale", type=float, default=None,
                        help="run as on a screen scaled this much (Windows' display scale: 1.25 for 125 %%)")
    args = parser.parse_args()
    sys.stdout.reconfigure(errors="backslashreplace")

    exe = args.build_dir.resolve() / "bin" / "FreeCAD.exe"
    suites = ",".join(args.suites)
    log_dir = REPO / "build" / "test-logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / (log_name(args.suites) + ".log")

    with tempfile.TemporaryDirectory(prefix="studio-gui-test-") as tmp:
        env = dict(os.environ)
        env.update(make_profile(Path(tmp), SETTINGS))
        if args.scale:
            env["QT_SCALE_FACTOR"] = str(args.scale)
        # Every thread's stack every 4 minutes, so a hang says where it is (StudioTests/gui/stacks.py)
        stacks_path = log_path.with_suffix(".stacks.txt")
        stacks_path.unlink(missing_ok=True)
        env["STUDIO_STACKS_FILE"] = str(stacks_path)
        env["STUDIO_STACKS_EVERY"] = os.environ.get("STUDIO_STACKS_EVERY", "240")
        try:
            proc = subprocess.run(
                [str(exe), "-t", suites],
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=args.timeout,
            )
            output, code = proc.stdout, proc.returncode
        except subprocess.TimeoutExpired as hung:
            output = hung.output or ""
            if isinstance(output, bytes):
                output = output.decode("utf-8", errors="replace")
            output += (
                f"\nERROR: FreeCAD did not exit within {args.timeout} s and was killed"
                " (a test hung, a dialog is waiting for input, or the tests need more time).\n"
            )
            if stacks_path.exists():
                output += last_stacks(stacks_path.read_text(encoding="utf-8", errors="replace"))
            code = 124

    sys.stdout.write(output)
    log_path.write_text(output, encoding="utf-8", errors="replace")
    result = verdict(output, code)
    if result != code and not RAN.search(output):
        print("\nERROR: no tests ran (a suite didn't load: see the traceback above).")
    elif result != code:
        print("\nERROR: FreeCAD crashed (see the messages above), although its exit code was 0.")
    print(f"\nlog: {log_path}\nexit code: {result}")
    return result


if __name__ == "__main__":
    sys.exit(main())
