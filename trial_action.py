# Copyright © 2026 AiSSAY, Inc. All rights reserved.
# Use is governed by the LICENSE file that ships with this copy.
"""
trial_action.py — what action.yml runs on a pull request.

    - uses: AiSSAY-io/Trial-Plate@main
      with:
        files: evals/**/*.jsonl

It reads the settings the action was given, finds the files they name, and
reads them once. What it found is told three times: as notes on the lines, as
a page in the job's summary, and as a yes or no for the next step. The last
two are files GitHub names for that, and they are all that is written. The
command, `trial_plate.py`, does not use this file and writes nothing.
"""
from __future__ import annotations

import glob
import os
import pathlib
import sys

if __name__ == "__main__":
    sys.dont_write_bytecode = True

import eval_lint                                             # noqa: E402
import trial_ci                                              # noqa: E402


def matched(pattern: str) -> list:
    """The files one pattern names, `**` being any number of folders. A
    file whose own name has brackets in it is that file. Written the way a
    pull request writes them, whatever computer this is."""
    names = [pattern] if os.path.isfile(pattern) else sorted(glob.glob(pattern, recursive=True))
    return [pathlib.PurePath(n).as_posix() for n in names if os.path.isfile(n)]


def on_a_pull_request(env) -> int:
    """The settings, by the names action.yml gives them. 0 when the job may
    go on, 1 when something was found, 2 when it could not read what it was
    asked to: a check that read nothing is not a pass."""
    def said(name: str) -> str:
        return (env.get(name) or "").strip()

    def write(name: str, text: str) -> None:
        if env.get(name):
            with open(env[name], "a", encoding="utf-8", newline="\n") as f:
                f.write(text)

    def stop(why: str) -> int:
        print(f"::error title=Trial Plate::{trial_ci._data(why)}")
        return 2
    files = []
    for pattern in filter(None, (p.strip() for p in (env.get("FILES") or "").splitlines())):
        found = matched(pattern)
        if not found:
            return stop(f"No file matches {pattern}")
        files += found
    if not files and not said("RESULTS"):
        return stop("Name at least one file, or a results file")
    page = []

    def say(res: dict) -> str:
        page.append(trial_ci.markdown(res))
        return trial_ci.github(res)
    code = eval_lint.main(
        [*(["--results", said("RESULTS")] if said("RESULTS") else []), *(["--stateful"] if said("STATEFUL") == "true" else []),
         *(["--strict"] if said("STRICT") == "true" else []), "--", *files], prog="trial_plate.py", say=say)
    write("GITHUB_STEP_SUMMARY", "".join(page))
    write("GITHUB_OUTPUT", f"findings={'true' if code == 1 else 'false'}\n")
    return 0 if code == 1 and said("FAIL") == "false" else code


if __name__ == "__main__":
    for _stream in (sys.stdout, sys.stderr):             # GitHub reads UTF-8, on whichever of its computers this is
        _stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.exit(on_a_pull_request(os.environ))
