# Copyright © 2026 AiSSAY, Inc. All rights reserved.
# Use is governed by the LICENSE file that ships with this copy.
"""
trial_connect.py — what an assistant can ask of Trial Plate.

    "I got 71 out of 100 with the new prompt and 64 with the old. Is it better?"
    "Is anything wrong with this prompt?"
    "Check the evaluation in my downloads."

Four tools, and connect.json says each to the assistant: `trial_gap` does the
arithmetic on two scores; `trial_check` reads a prompt, or the files of an
evaluation; `trial_compare` holds two prompts meant to differ in one thing
side by side; and `trial_page` opens Trial Plate's own page, to drop files
on. It is Trial Plate underneath, unchanged: the same checks and the same
words (trial_page.check, eval_lint.run, eval_facts).

A FILE IS READ WHERE IT IS, or from what is pasted. A Mac keeps other apps
out of some folders until the person says they may look, and then a file
there cannot be opened: the answer says so, and what to do about it.

    python3 trial_plate.py --mcp         speak MCP, for a program that takes a server of that kind
    python3 trial_connect.py --call      one question on standard input, one answer on standard output

tools_connect.py is what stands between this and whatever asks.
"""
from __future__ import annotations

import os
import pathlib
import shutil
import sys
import tempfile

if __name__ == "__main__":
    sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import eval_facts                   # noqa: E402
import eval_lint                    # noqa: E402
import tools_connect as C           # noqa: E402
import trial_page                   # noqa: E402
import trial_plate                  # noqa: E402

KINDS = (".jsonl", ".json", ".csv", ".tsv", ".yaml", ".yml", ".py", ".js", ".ts", ".mjs", ".eval", ".txt", ".md", ".prompt")
NOT_IN = frozenset(("node_modules", "__pycache__", "venv", ".venv", "site-packages", "dist", "build"))
MOST_FILES, MOST_BYTES = 200, 200 * 1024 * 1024
NAME = {"false_premise": "false premise", "confounded_pair": "differs in more than one thing", "declines_scored_as_failures": "declines scored as wrong answers",
        "credit_without_an_answer": "credit without an answer", "possible_false_premise": "worth a look"}
SHUT = ("This computer would not let {who} be opened. A Mac keeps apps out of Desktop, Documents and Downloads until the person allows it: System Settings, Privacy & "
        "Security, Files and Folders. Or they can attach the file here, or paste it, and you pass its text on as `text`; or trial_page opens a page they can drop it on.")
HOW = ("A finding is something to read, not a verdict: say what it found, where, and what to change. 'worth a look' is true or not by how their harness is run, so ask. "
       "A clean result means that none of the wordings it knows was there, and not that the evaluation is right. " + C.QUOTED)


# ---- the files ------------------------------------------------------------------------

def _files(q: dict) -> tuple:
    """([files], what was passed over) for the files and folders named."""
    named = q.get("files")
    named = [named] if isinstance(named, str) else named
    if not isinstance(named, (list, tuple)) or not named or not all(isinstance(x, str) and x.strip() for x in named):
        raise C.Mistake("`files` is a list of files or folders on this computer, each by its whole path")
    out, over, size = [], 0, 0
    for raw in named:
        p = pathlib.Path(os.path.expanduser(raw.strip().strip("\"'")))
        if not p.is_absolute():
            raise C.Mistake(f"{raw!r} is not a whole path. Ask the person where it is, or for its text")
        try:
            os.stat(p)
        except FileNotFoundError:
            raise C.Mistake(f"there is nothing at {raw}") from None
        except OSError:
            raise C.Mistake(SHUT.format(who=raw)) from None
        if not p.is_dir():
            try:
                with open(p, "rb"):
                    pass
            except OSError:
                raise C.Mistake(SHUT.format(who=raw)) from None
            out.append(p)
            continue
        try:
            os.listdir(p)
        except OSError:
            raise C.Mistake(SHUT.format(who=raw)) from None
        for d, dirs, files in os.walk(p):
            dirs[:] = sorted(x for x in dirs if x not in NOT_IN and not x.startswith("."))
            for f in sorted(files):
                q_ = pathlib.Path(d) / f
                if q_.suffix.lower() not in KINDS or f.startswith("."):
                    continue
                try:
                    n = q_.stat().st_size
                except OSError:
                    continue
                if len(out) >= MOST_FILES or size + n > MOST_BYTES:
                    over += 1
                    continue
                size += n
                out.append(q_)
    if not out:
        raise C.Mistake(f"there is no file there of a kind it reads: {', '.join(KINDS)}")
    return out, over


# ---- how it is told ---------------------------------------------------------------------

def _finding(f: dict) -> dict:
    out = {"what": NAME.get(f["check"], f["check"]), "why": f.get("problem") or ""}
    if f.get("context"):
        out["in_the_prompt"] = "".join(f["context"])[:500]
        out["the_words"] = f.get("matched") or f["context"][1]
    if f.get("try"):
        out["try_instead"] = f["try"]
    if f.get("ways"):
        out["they_differ_in"] = [_way(w) for w in f["ways"][:8]]
    at = ", ".join(str(x) for x in (f.get("scored") or pathlib.Path(str(f.get("file") or "")).name, f.get("item") or f.get("pair"), f.get("where")) if x)
    return {**out, **({"where": at} if at else {})}


def _way(w: dict) -> str:
    if w["kind"] == "swap":
        return f"\"{w['a']}\" in one, \"{w['b']}\" in the other"
    return f"only in {'the first' if w['kind'] == 'only_a' else 'the second'}: \"{w.get('a') or w.get('b')}\""


def _told(res: dict, clean: str, reworded: str = "") -> dict:
    n, look = len(res["findings"]), len(res["possible"])
    rows = sum(int(a.get("rows") or 0) for a in res["scored"])
    read = " and ".join(x for x in (f"{res['prompts']:,} prompt{'' if res['prompts'] == 1 else 's'}" if res["prompts"] else "", f"{rows:,} scored result{'' if rows == 1 else 's'}" if rows else "") if x)
    out = {"read": read or "nothing it could use",
           "in_short": f"{n} thing{'' if n == 1 else 's'} to put right." if n else f"Nothing it is sure of, and {look} worth a look." if look else "Nothing found." if read else "Nothing in it was read as a prompt or a score.",
           "to_put_right": [_finding(f) for f in res["findings"][:8]]}
    if n > 8:
        out["and_more"] = f"{n - 8} more. trial_page shows them all."
    if look:
        out["worth_a_look"] = [_finding(f) for f in res["possible"][:4]]
    if res["facts"]:
        out["worth_knowing"] = [f["text"] for f in res["facts"][:10]]
    if reworded:
        out["the_same_prompt_put_right"] = reworded
    if not n:
        out["what_clean_means"] = clean
    if res["errors"]:
        out["could_not_read"] = [str(e)[-240:] for e in res["errors"][:5]]
    return {**out, "how_to_tell_it": HOW}


# ---- the four ---------------------------------------------------------------------------

def _check(q: dict) -> dict:
    keeps = C.yes(q, "keeps_context")
    if C.yes(q, "sample"):
        r = trial_page.check({"sample": True, "stateful": keeps})
        return {"this_is": "an example: a small made-up evaluation with one of each thing wrong", **_told(r, r["clean"])}
    text = q.get("text")
    if text is not None and not isinstance(text, str):
        raise C.Mistake("`text` is the text of one prompt, or of one file")
    if text and text.strip():
        name = pathlib.PurePosixPath(C.words(q, "name").replace("\\", "/")).name
        if pathlib.PurePosixPath(name).suffix.lower() in KINDS[:11]:
            d = pathlib.Path(tempfile.mkdtemp(prefix="trial-plate-"))
            try:
                (d / name[-120:]).write_text(text, encoding="utf-8")
                res = trial_page._bare(trial_page.of_files([d / name[-120:]], keeps))
            finally:
                shutil.rmtree(d, ignore_errors=True)
            return _told(res, eval_lint.what_clean_means(res))
        r = trial_page.check({"text": text, "stateful": keeps})
        return _told(r, r["clean"], r["reworded"])
    if q.get("files"):
        paths, over = _files(q)
        res = trial_page.of_files(paths, keeps)
        out = {"files": [p.name for p in paths[:12]] + ([f"and {len(paths) - 12} more"] if len(paths) > 12 else []), **_told(res, eval_lint.what_clean_means(res))}
        if over:
            out["not_read"] = f"{over} more files in there: that is more than one question reads. Name the ones that matter."
        return out
    raise C.Mistake("give it a prompt or a file's text as `text`, or `files` on this computer, or `sample`: true for an example")


def _compare(q: dict) -> dict:
    a, b = C.words(q, "a"), C.words(q, "b")
    if not a or not b:
        raise C.Mistake("`a` and `b` are the whole text of the two prompts")
    r = trial_page.compare({"a": a, "b": b})
    return {"in_short": r["said"], "they_differ_in": [_way(w) for w in r["ways"][:12]],
            **({"asked_for_only_in_the_first": r["fields_only_a"]} if r.get("fields_only_a") else {}), **({"asked_for_only_in_the_second": r["fields_only_b"]} if r.get("fields_only_b") else {}),
            "how_to_tell_it": "If they differ in more than the one thing that was meant, a gap between their results cannot be put down to that one thing. Say which differences are extra, and offer the second prompt with only the meant one left in."}


def _gap(q: dict) -> dict:
    n1, n2 = C.whole(q, "of_a", None, 1), C.whole(q, "of_b", None, 1)
    k1, k2 = C.whole(q, "right_a", None, 0), C.whole(q, "right_b", None, 0)
    if None in (n1, n2, k1, k2):
        raise C.Mistake("it needs four whole numbers: `right_a` of `of_a`, and `right_b` of `of_b`. From a percentage, ask how many questions there were")
    if k1 > n1 or k2 > n2:
        raise C.Mistake("more right than there were questions: check which number is which")
    only_a, only_b = C.whole(q, "only_a_right", None, 0), C.whole(q, "only_b_right", None, 0)
    paired = only_a is not None and only_b is not None
    if paired and (n1 != n2 or only_a > k1 or only_b > k2 or only_a - only_b != k1 - k2):
        raise C.Mistake("`only_a_right` and `only_b_right` are for two that answered the same questions, and their difference is the difference between the two scores: check the four numbers")
    p1, p2 = k1 / n1, k2 / n2
    p = eval_facts.mcnemar(only_a, only_b) if paired else eval_facts.fisher(k1, n1, k2, n2)
    f, luck = eval_facts, p >= 0.05

    def side(k, n):
        lo, hi = f.wilson(k, n)
        return {"score": f"{f._pct(k / n)} ({k:,} of {n:,})", "really_somewhere_between": f"{f._pct(lo)} and {f._pct(hi)}"}
    said = (f"The two scores are the same, {f._pct(p1)}." if p1 == p2 else
            f"{f._pct(p1)} against {f._pct(p2)}: with no real difference at all, a gap this size would turn up {f._often(p)} ({f._p(p)}). "
            + ("That can be luck, so this does not show that one is better." if luck else "That is hard to put down to luck."))
    out = {"in_short": said, "a": side(k1, n1), "b": side(k2, n2), "worked_out_by": "McNemar's exact test, question by question" if paired else "Fisher's exact test, by the totals"}
    need = f.enough(p1, p2)
    if luck and need:
        near = max(10, round(need, 1 - len(str(need)) + 1))            # two figures: it is a guide and not a sum
        out["to_settle_it"] = f"About {near:,} questions each, if the real gap is the size of this one."
    if not paired and n1 == n2:
        out["sharper"] = ("If both answered the same questions, there is a sharper test: how many did only the first get right (`only_a_right`), and how many only the second (`only_b_right`)?")
    return {**out, "how_to_tell_it": "Lead with whether it could be luck. It knows nothing of other comparisons that were tried and not mentioned: if there were several, say that one of them was bound to look good."}


def _page(q: dict) -> dict:
    return C.open_page([str(pathlib.Path(trial_plate.__file__).resolve()), "--open", *(["--sample"] if C.yes(q, "sample") else [])])


TOOLS = {"trial_check": _check, "trial_gap": _gap, "trial_compare": _compare, "trial_page": _page}


def serve() -> int:
    return C.speak(C.table("trial-plate"), TOOLS, trial_plate.version())


if __name__ == "__main__":
    sys.exit(C.main(sys.argv[1:], TOOLS, __doc__))
