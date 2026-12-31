# Copyright © 2026 AiSSAY, Inc. All rights reserved.
# Use is governed by the LICENSE file that ships with this copy.
"""
trial_ci.py — the same result, for a pull request.

    python3 trial_plate.py --github  evals/*.jsonl     # GitHub: notes on the lines themselves
    python3 trial_plate.py --markdown evals/*.jsonl    # a page of Markdown, for a job's summary
    python3 trial_plate.py --sarif   evals/*.jsonl     # SARIF 2.1.0: code scanning, Azure DevOps, an editor
    python3 trial_plate.py --junit   evals/*.jsonl     # JUnit's XML: Jenkins, GitLab, CircleCI, Buildkite
    python3 trial_plate.py --gitlab  evals/*.jsonl     # GitLab's Code Quality report

On a pull request `trial_action.py` has the first two from one reading. A prompt is
somebody else's text, so everything taken from one is escaped here: in a
workflow command a line break would start a second command, and in Markdown a
bar would start a second column.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
from xml.sax.saxutils import escape, quoteattr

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


# ---- the formats other systems take ------------------------------------------------

_RULES = {
    "false_premise": ("The prompt tells the model it did work it has no record of doing", "warning", "major",
                      "A fresh call has done nothing yet. A model that plays along is scored, and one that says so is marked as having failed."),
    "confounded_pair": ("Two prompts compared as if one thing changed between them, where more than one did", "warning", "major",
                        "Whatever the two arms score, the difference cannot be put down to the thing the comparison is named for."),
    "declines_scored_as_failures": ("Refusals, empty replies or replies cut short, scored as wrong answers", "warning", "major",
                                    "It drags a capability score down for a reason that is not capability. Report declines as their own count."),
    "credit_without_an_answer": ("Replies with no answer in them, scored as correct", "warning", "major", "Check what the scorer does with an empty reply."),
    "possible_false_premise": ("The prompt refers to work the model may not have done in this call", "note", "info",
                               "True if the same call asks for the work first, or the harness keeps the model's context, and a false premise if not."),
}
_HOME = "https://github.com/AiSSAY-io/Trial-Plate"


def _each(res: dict) -> list:
    """(the finding, its file, its line, in words) for everything found, in order."""
    out = []
    for f in res["findings"] + res["possible"]:
        where = str(f.get("file") or next((a["file"] for a in res.get("scored") or [] if f in a.get("findings", ())), "") or "results")
        line = re.search(r"\b(?:line|row) (\d+)", f.get("where") or "")
        what = str(f.get("item") or f.get("pair") or "")
        words = re.sub(r"\s+", " ", (f"{what}: " if what else "") + _words(f)).strip()
        out.append((f, pathlib.PurePath(where).as_posix(), int(line.group(1)) if line else 1, words))
    return out


def _mark(f, where, words) -> str:
    """The same finding keeps the same mark when lines move above it."""
    return hashlib.sha256("\0".join((f["check"], where, words)).encode("utf-8", "replace")).hexdigest()


def sarif(res: dict, version: str = "") -> str:
    rules = list(_RULES)
    return json.dumps({
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json", "version": "2.1.0",
        "runs": [{"tool": {"driver": {"name": "Trial Plate", "informationUri": _HOME, **({"semanticVersion": version} if version else {}), "rules": [
            {"id": k, "name": "".join(w.title() for w in k.split("_")), "shortDescription": {"text": short}, "fullDescription": {"text": full},
             "helpUri": _HOME + "#readme", "defaultConfiguration": {"level": level}} for k, (short, level, _, full) in _RULES.items()]}},
            "invocations": [{"executionSuccessful": not res["errors"], "toolExecutionNotifications": [{"level": "error", "message": {"text": str(e)}} for e in res["errors"]]}],
            "results": [{"ruleId": f["check"], "ruleIndex": rules.index(f["check"]), "level": "warning" if res.get("strict") else _RULES[f["check"]][1], "message": {"text": words},
                         "locations": [{"physicalLocation": {"artifactLocation": {"uri": where}, "region": {"startLine": line}}}],
                         "partialFingerprints": {"trialPlate/v1": _mark(f, where, words)}} for f, where, line, words in _each(res)]}]}, indent=2) + "\n"


def gitlab(res: dict, version: str = "") -> str:
    return json.dumps([{"description": f"{CHECK_NAME[f['check']]}. {words}", "check_name": f"trial-plate/{f['check']}", "fingerprint": _mark(f, where, words),
                        "severity": _RULES[f["check"]][2], "location": {"path": where, "lines": {"begin": line}}} for f, where, line, words in _each(res)], indent=2) + "\n"


def junit(res: dict, version: str = "") -> str:
    """One case for each thing it is sure of, and one that passes for each
    file with none. What it is not sure of is in the output, and fails
    nothing unless --strict was asked for."""
    clean = lambda s: re.sub("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff\ud800-\udfff]", "\ufffd", str(s))           # noqa: E731
    sure = [x for x in _each(res) if res.get("strict") or x[0]["check"] != "possible_false_premise"]
    files = [pathlib.PurePath(str(f["file"])).as_posix() for f in res["files"]]
    files += [w for w in dict.fromkeys(x[1] for x in sure) if w not in files]
    cases, n = [], 0
    for where in files:
        mine = [x for x in sure if x[1] == where]
        read = next((f["prompts"] for f in res["files"] if pathlib.PurePath(str(f["file"])).as_posix() == where), None)
        rows = []
        for f, _, line, words in mine:
            title = f"{CHECK_NAME[f['check']]}: {f.get('item') or f.get('pair') or 'the scores'}"
            rows.append(f"    <testcase classname={quoteattr(clean(where))} name={quoteattr(clean(title))} file={quoteattr(clean(where))} line=\"{line}\">"
                        f"<failure type={quoteattr(f['check'])} message={quoteattr(clean(words[:200]))}>{escape(clean(words))}</failure></testcase>")
        if not mine:
            rows.append(f"    <testcase classname={quoteattr(clean(where))} name={quoteattr(f'{read} prompts read' if read is not None else 'read')}/>")
        n += len(rows)
        cases.append(f"  <testsuite name={quoteattr(clean(where))} tests=\"{len(rows)}\" failures=\"{len(mine)}\">\n" + "\n".join(rows) + "\n  </testsuite>")
    for e in res["errors"]:
        n += 1
        cases.append(f"  <testsuite name=\"could not read\" tests=\"1\" errors=\"1\">\n    <testcase classname=\"could not read\" name={quoteattr(clean(e)[:200])}>"
                     f"<error message={quoteattr(clean(e)[:200])}/></testcase>\n  </testsuite>")
    return (f"<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<testsuites name=\"Trial Plate\" tests=\"{n}\" failures=\"{len(sure)}\" errors=\"{len(res['errors'])}\">\n"
            + "\n".join(cases) + "\n</testsuites>\n")
