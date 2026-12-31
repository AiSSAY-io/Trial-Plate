# Copyright © 2026 AiSSAY, Inc. All rights reserved.
# Use is governed by the LICENSE file that ships with this copy.
"""
trial_ci.py — the same result, for a pull request.

    python3 trial_plate.py --github  evals/*.jsonl     # notes on the lines themselves
    python3 trial_plate.py --markdown evals/*.jsonl    # a page for the job's summary

On a pull request `trial_action.py` has both from one reading. A prompt is
somebody else's text, so everything taken from one is escaped here: in a
workflow command a line break would start a second command, and in Markdown a
bar would start a second column.
"""
from __future__ import annotations

import pathlib
import re

CHECK_NAME = {"false_premise": "False premise", "confounded_pair": "Differs in more than one thing",
              "declines_scored_as_failures": "Declines scored as wrong answers",
              "credit_without_an_answer": "Credit without an answer", "possible_false_premise": "Worth a look"}
SHOWN = 50


def _data(s) -> str:
    return re.sub(r"\s+", " ", str(s)).strip().replace("%", "%25")


def _prop(s) -> str:
    return _data(s).replace(":", "%3A").replace(",", "%2C")


def _words(f: dict) -> str:
    said = f"\"{f['matched']}\" {f['problem']}." if f.get("matched") else f["problem"]
    return said + (f" Try: \"{f['try']}\", and show it the record." if f.get("try") else "")


def github(res: dict) -> str:
    """Workflow commands: a warning on the line of each finding, a notice
    for each thing worth a look or worth knowing."""
    out = []
    for level, found in (("warning", res["findings"]), ("warning" if res.get("strict") else "notice", res["possible"])):
        for f in found[:SHOWN]:
            line = re.search(r"\b(?:line|row) (\d+)", f.get("where") or "")
            where = "".join([f"file={_prop(f['file'])}," if f.get("file") else "",
                             f"line={line.group(1)}," if line and f.get("file") else ""])
            what = f.get("item") or f.get("pair") or ""
            out.append(f"::{level} {where}title={_prop('Trial Plate, ' + CHECK_NAME.get(f['check'], f['check']))}::"
                       + _data((f"{what}: " if what else "") + _words(f)))
    out += [f"::notice title={_prop('Trial Plate, Worth knowing')}::{_data(f['text'])}" for f in res.get("facts", [])[:SHOWN]]
    out += [f"::error title={_prop('Trial Plate, Could not read')}::{_data(e)}" for e in res["errors"]]
    n = len(res["findings"])
    out.append(f"Trial Plate read {res['prompts']} prompt{'' if res['prompts'] == 1 else 's'} and found "
               f"{n} thing{'' if n == 1 else 's'} it is sure of.")
    return "\n".join(out)


def _cell(s) -> str:
    s = re.sub(r"\s+", " ", str(s)).strip().replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return re.sub(r"([\\`*_{}\[\]|#!~])", r"\\\1", s)


def markdown(res: dict) -> str:
    """The result as a page of Markdown, for the job's summary."""
    from eval_lint import HOW_OFTEN_RIGHT, what_clean_means
    n = len(res["findings"])
    out = ["## Trial Plate", "", f"Read {res['prompts']} prompt{'' if res['prompts'] == 1 else 's'}. "
           + (f"**{n} finding{'' if n == 1 else 's'}.**" if n else "**No finding.**"), ""]

    def table(rows):
        out.extend(["| Where | What |", "|---|---|"])
        for f in rows[:SHOWN]:
            at = " ".join(x for x in (pathlib.Path(f["file"]).name if f.get("file") else "",
                                      str(f.get("item") or f.get("pair") or ""), f.get("where") or "") if x)
            out.append(f"| {_cell(at) or 'results'} | **{CHECK_NAME.get(f['check'], f['check'])}.** {_cell(_words(f))} |")
        if len(rows) > SHOWN:
            out.append(f"| | and {len(rows) - SHOWN} more |")
        out.append("")
    if n:
        table(res["findings"])
        if any(f["check"] == "false_premise" for f in res["findings"]):
            out += [HOW_OFTEN_RIGHT, ""]
    else:
        out += [what_clean_means(res), ""]
    if res["possible"]:
        out += ["<details><summary>Worth a look: true or not by how your harness is run</summary>", ""]
        table(res["possible"])
        out += ["</details>", ""]
    if res.get("facts"):
        out += ["**Worth knowing**", ""] + [f"- {_cell(f['text'])}" for f in res["facts"][:SHOWN]] + [""]
    out += [f"- Could not read: {_cell(e)}" for e in res["errors"]]
    return "\n".join(out).rstrip() + "\n"
